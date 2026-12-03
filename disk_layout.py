"""Pure disk-layout policy and Archinstall-compatible serialization."""
import uuid
import json
import subprocess

FILESYSTEMS = ('ext4', 'btrfs', 'xfs', 'f2fs', 'ext3', 'ext2')
OTHER_FORMATS = ('fat12', 'fat16', 'fat32', 'ntfs', 'linux-swap')
FILESYSTEM_PACKAGES = {'btrfs': 'btrfs-progs', 'xfs': 'xfsprogs', 'f2fs': 'f2fs-tools'}
MIN_ROOT_MIB = 20 * 1024
MIN_HOME_MIB = 8 * 1024
ESP_TYPES = {'c12a7328-f81f-11d2-ba4b-00a0c93ec93b', '0xef'}


def probe_partitions(disk, runner=subprocess.run):
    """Read only a selected disk's direct partitions; never infer a missing device."""
    result = runner(['lsblk', '--json', '--tree', '--paths', '--bytes', '--output',
                     'PATH,TYPE,FSTYPE,SIZE,START,LOG-SEC,PARTTYPE,PARTN,PTTYPE,MOUNTPOINTS', disk],
                    capture_output=True, text=True, check=True)
    devices = json.loads(result.stdout).get('blockdevices', [])
    if len(devices) != 1 or devices[0].get('path') != disk or devices[0].get('type') != 'disk':
        raise ValueError('policy_disk_missing')
    table = (devices[0].get('pttype') or '').lower()
    if table not in ('gpt', 'dos'):
        raise ValueError('disk_existing_table')
    partitions = []
    for child in devices[0].get('children', []):
        if child.get('type') != 'part':
            continue
        if table == 'dos' and (not isinstance(child.get('partn'), int) or child['partn'] > 4):
            continue
        path, size, start = child.get('path'), child.get('size'), child.get('start')
        sector = child.get('log-sec') or devices[0].get('log-sec')
        if not isinstance(path, str) or not path.startswith(disk) or not all(
            isinstance(value, int) and value > 0 for value in (size, start, sector)
        ) or size % sector or (start * 512) % sector:
            continue
        # lsblk START is always counted in 512-byte sectors, even on 4K-native disks.
        partitions.append({'path': path, 'size': size, 'start': start * 512 // sector,
                           'sector_size': sector, 'fs': (child.get('fstype') or '').lower(),
                           'parttype': (child.get('parttype') or '').lower(),
                           'mounted': any(child.get('mountpoints') or [])})
    return partitions


def build_existing_partitions(partitions, root_path, boot_path, home_path=None,
                              root_fs='ext4', home_fs=None, format_home=False,
                              format_boot=False, uefi=True, kernel_count=1,
                              compression=True):
    """Describe explicit partition assignments without wiping the whole disk."""
    by_path = {part['path']: part for part in partitions}
    selected = [path for path in (root_path, boot_path, home_path) if path]
    if not root_path or not boot_path or len(set(selected)) != len(selected) or any(
        path not in by_path for path in selected
    ):
        raise ValueError('disk_existing_selection')
    if root_fs not in FILESYSTEMS:
        raise ValueError('disk_invalid_filesystem')
    root, boot = by_path[root_path], by_path[boot_path]
    if any(by_path[path]['mounted'] for path in selected):
        raise ValueError('policy_disk_mounted')
    if root['size'] < MIN_ROOT_MIB * 1024**2:
        raise ValueError('disk_layout_space')
    boot_fs = 'fat32' if uefi else 'ext4'
    if not format_boot and boot['fs'] not in (('vfat', 'fat32') if uefi else ('ext4',)):
        raise ValueError('disk_existing_boot_invalid')
    if uefi and boot['parttype'] not in ESP_TYPES:
        raise ValueError('disk_existing_boot_invalid')
    if boot['size'] < max(512, 256 * kernel_count) * 1024**2:
        raise ValueError('disk_existing_boot_size')
    if home_path:
        home = by_path[home_path]
        if home['size'] < MIN_HOME_MIB * 1024**2:
            raise ValueError('disk_layout_space')
        effective_home_fs = home_fs or home['fs']
        if effective_home_fs not in FILESYSTEMS or (not format_home and effective_home_fs != home['fs']):
            raise ValueError('disk_invalid_filesystem')
    else:
        home, effective_home_fs = None, None

    def part(source, fs, mount, status, flags):
        sector = {'unit': 'B', 'value': source['sector_size']}
        units = lambda value: {'sector_size': sector, 'unit': 'sectors', 'value': value}
        return {'btrfs': [], 'flags': flags, 'fs_type': fs,
                'start': units(source['start']),
                'size': units(source['size'] // source['sector_size']),
                'mount_options': ['noatime', 'compress=zstd'] if fs == 'btrfs' and compression else [],
                'mountpoint': mount, 'status': status, 'type': 'primary',
                'dev_path': source['path'], 'obj_id': str(uuid.uuid4())}

    boot_part = part(boot, boot_fs, '/boot', 'modify' if format_boot else 'existing',
                     ['boot', 'esp'] if uefi else ['boot'])
    root_part = part(root, root_fs, '/', 'modify', [])
    if root_fs == 'btrfs':
        root_part['mountpoint'] = None
        root_part['btrfs'] = [
            {'name': '@', 'mountpoint': '/'},
            {'name': '@log', 'mountpoint': '/var/log'},
            {'name': '@cache', 'mountpoint': '/var/cache'},
            {'name': '@snapshots', 'mountpoint': '/.snapshots'},
        ]
        if not home:
            root_part['btrfs'].append({'name': '@home', 'mountpoint': '/home'})
    result = [boot_part, root_part]
    if home:
        result.append(part(home, effective_home_fs, '/home',
                           'modify' if format_home else 'existing', []))
    return result


def partition_device(disk, number):
    return f'{disk}{"p" if disk[-1].isdigit() else ""}{number}'


def build_partitions(size_bytes, uefi, kernel_count, root_fs='ext4', separate_home=False,
                     home_fs='ext4', root_gib=50, compression=True):
    if root_fs not in FILESYSTEMS or home_fs not in FILESYSTEMS:
        raise ValueError('disk_invalid_filesystem')
    if size_bytes < 25 * 1024**3:
        raise ValueError('policy_disk_size')
    if kernel_count < 1:
        raise ValueError('policy_kernel')
    boot_mib = max(1024, 512 * kernel_count)
    usable_mib = size_bytes // (1024**2) - boot_mib - 2
    root_mib = int(root_gib * 1024) if separate_home else usable_mib
    home_mib = usable_mib - root_mib if separate_home else 0
    if root_mib < MIN_ROOT_MIB or (separate_home and home_mib < MIN_HOME_MIB):
        raise ValueError('disk_layout_space')

    def part(start, size, fs, mount, flags):
        def units(value):
            return {'sector_size': {'unit': 'B', 'value': 512}, 'unit': 'MiB', 'value': value}
        options = ['noatime', 'compress=zstd'] if fs == 'btrfs' and compression else []
        return {'btrfs': [], 'flags': flags, 'fs_type': fs, 'start': units(start),
                'size': units(size), 'mount_options': options, 'mountpoint': mount,
                'status': 'create', 'type': 'primary', 'dev_path': None, 'obj_id': str(uuid.uuid4())}
    partitions = [part(1, boot_mib, 'fat32' if uefi else 'ext4', '/boot',
                       ['boot', 'esp'] if uefi else ['boot']),
                  part(1 + boot_mib, root_mib, root_fs, '/', [])]
    if root_fs == 'btrfs':
        root = partitions[1]
        root['mountpoint'] = None
        root['btrfs'] = [
            {'name': '@', 'mountpoint': '/'},
            {'name': '@log', 'mountpoint': '/var/log'},
            {'name': '@cache', 'mountpoint': '/var/cache'},
            {'name': '@snapshots', 'mountpoint': '/.snapshots'},
        ]
        if not separate_home:
            root['btrfs'].append({'name': '@home', 'mountpoint': '/home'})
    if separate_home:
        partitions.append(part(1 + boot_mib + root_mib, home_mib, home_fs, '/home', []))
    return partitions


def mount_specs(config):
    """Derive a strict post-install mount plan from the exact generated layout."""
    layout = config['disk_config']
    devices = layout['device_modifications']
    if len(devices) != 1:
        raise ValueError('Expected one installation disk.')
    disk = devices[0]['device']
    if not disk.startswith('/dev/') or '..' in disk.split('/'):
        raise ValueError('Invalid installation disk.')
    encrypted = set(layout.get('disk_encryption', {}).get('partitions', []))
    encryption = layout.get('disk_encryption')
    if encryption and (encryption.get('encryption_type') != 'luks' or encryption.get('lvm_volumes')):
        raise ValueError('Post-install mounting supports partition-based LUKS only.')
    result = []
    partitions = devices[0]['partitions']
    ids = {part['obj_id'] for part in partitions}
    if not encrypted.issubset(ids):
        raise ValueError('Unknown encrypted partition ID.')
    allowed_mounts = {'/', '/boot', '/home', '/var/log', '/var/cache', '/.snapshots'}
    for index, part in enumerate(partitions, 1):
        filesystem = part['fs_type']
        if filesystem not in (*FILESYSTEMS, 'fat32') or part['status'] not in ('create', 'modify', 'existing'):
            raise ValueError('Unsupported partition layout.')
        options = list(part['mount_options'])
        if set(options) - {'noatime', 'compress=zstd'}:
            raise ValueError('Unsupported mount options.')
        subvolumes = part['btrfs']
        if subvolumes and filesystem != 'btrfs':
            raise ValueError('Subvolumes require Btrfs.')
        mounts = subvolumes or [{'name': None, 'mountpoint': part['mountpoint']}]
        for item in mounts:
            point = item['mountpoint']
            if point not in allowed_mounts:
                raise ValueError('Unexpected mountpoint.')
            name = item['name']
            if name is not None:
                if name not in {'@', '@home', '@log', '@cache', '@snapshots'}:
                    raise ValueError('Unexpected subvolume.')
                mount_options = options + ['subvol=' + name]
            else:
                mount_options = options
            is_encrypted = part['obj_id'] in encrypted
            if point == '/boot' and is_encrypted:
                raise ValueError('The boot partition must remain unencrypted.')
            device = part.get('dev_path') if part['status'] != 'create' else partition_device(disk, index)
            if not device or not device.startswith(disk) or '..' in device.split('/'):
                raise ValueError('Invalid partition device.')
            result.append({'device': device, 'mountpoint': point,
                           'filesystem': filesystem, 'options': mount_options, 'encrypted': is_encrypted})
    points = [item['mountpoint'] for item in result]
    if points.count('/') != 1 or points.count('/boot') != 1 or len(points) != len(set(points)):
        raise ValueError('Invalid or duplicate target mountpoints.')
    return sorted(result, key=lambda item: (len(item['mountpoint'].split('/')), item['mountpoint']))
