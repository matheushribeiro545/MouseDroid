"""Unpack what the APK build needs from Unity's Android module into .cache/unity-6000.3.13f1/android.

The same download and the same checks as the phone's build/UnityFetcher.kt, for a PC without
the Unity editor: Unity's macOS installer for the module (one .pkg, the same file on every OS),
checked against Unity's MD5, then only the files below taken out of it.

A .pkg is a xar archive: a fixed header, a deflate-compressed XML table of contents, then a
heap. The largest file in the heap is the Payload, one gzip stream of a cpio archive (odc).
Nothing here needs a native tool. The .pkg is 2.1 GB and the wanted files end 1.5 GB into the
payload, so the whole of it is read once; it stays in .cache/dl for the next unpack.

usage: fetch_unity_android.py <repo root>
"""
import gzip, hashlib, os, re, shutil, struct, sys, urllib.request, zlib

VERSION = '6000.3.13f1'
CHANGESET = '8c4f11e4fb20'
URL = (f'https://download.unity3d.com/download_unity/{CHANGESET}/MacEditorTargetInstaller/'
       f'UnitySetup-Android-Support-for-Editor-{VERSION}.pkg')
PKG_BYTES = 2_097_519_884
PKG_MD5 = 'e8e1c18a4a5ddea1d11f9d4ec4b80d2e'
WANTED = (                                              # as UnityFetcher.ANDROID_WANTED
    'Variations/il2cpp/Release/Libs/arm64-v8a/',
    'Variations/il2cpp/Release/StaticLibs/arm64-v8a/',
    'Variations/il2cpp/Release/Classes/',
    'Variations/il2cpp/Managed/',
    'Source/',
    'Data/Resources/',
)
CHECKED = {
    'Variations/il2cpp/Release/Libs/arm64-v8a/libunity.so': '54392cb6796d13d459842da854e9431094d20320c65f24f07e5526fef6c6a379',
    'Variations/il2cpp/Release/StaticLibs/arm64-v8a/baselib.a': 'cd8a347cf1c93e35588217a6625ebb39a7e813778cbfae9ac7fe404d9088dc86',
}
REQUIRED = list(CHECKED) + [
    'Variations/il2cpp/Release/Libs/arm64-v8a/libmain.so',
    'Variations/il2cpp/Release/Classes/classes.jar',
    'Variations/il2cpp/Managed/UnityEngine.CoreModule.dll',
    'Source/com/unity3d/player/UnityPlayerActivity.java',
    'Data/Resources/unity default resources',
]


def digest(path, algo):
    h = hashlib.new(algo)
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def download(pkg):
    part = pkg + '.part'
    if os.path.exists(pkg) and os.path.getsize(pkg) == PKG_BYTES:
        return
    if os.path.exists(part) and os.path.getsize(part) > PKG_BYTES:
        os.remove(part)
    for attempt in range(6):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have == PKG_BYTES:
            break
        print(f'downloading the Unity Android module: {have >> 20} of {PKG_BYTES >> 20} MB', flush=True)
        req = urllib.request.Request(URL, headers={'Range': f'bytes={have}-'} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(part, 'ab') as out:
                shutil.copyfileobj(r, out, 1 << 20)
        except OSError as e:
            print(f'  interrupted: {e}', flush=True)
    if os.path.getsize(part) != PKG_BYTES:
        sys.exit(f'{URL}: the download keeps failing')
    got = digest(part, 'md5')
    if got != PKG_MD5:
        os.remove(part)
        sys.exit(f'Unity Android module: expected md5 {PKG_MD5} but got {got}')
    os.replace(part, pkg)


def payload_extent(f):
    """(offset, length) of the xar heap's largest file, the Payload."""
    magic, header_size, _version, toc_compressed, _toc_size = struct.unpack('>IHHQQ', f.read(24))
    if magic != 0x78617221:
        sys.exit('not a xar archive (bad magic)')
    f.seek(header_size)
    toc = zlib.decompress(f.read(toc_compressed)).decode('utf-8')
    heap = header_size + toc_compressed
    best = None
    for chunk in toc.split('<file ')[1:]:
        data = re.search(r'<data>(.*?)</data>', chunk, re.S)
        if not data:
            continue
        offset = re.search(r'<offset>(\d+)</offset>', data.group(1))
        length = re.search(r'<length>(\d+)</length>', data.group(1))
        if offset and length and (best is None or int(length.group(1)) > best[1]):
            best = (int(offset.group(1)), int(length.group(1)))
    if best is None:
        sys.exit('no payload in the xar table of contents')
    return heap + best[0], best[1]


class Bounded:
    def __init__(self, f, length): self.f, self.left = f, length
    def read(self, n=-1):
        n = self.left if n < 0 else min(n, self.left)
        b = self.f.read(n); self.left -= len(b); return b


def read_exact(s, n):
    b = s.read(n)
    if len(b) != n:
        sys.exit('the payload ends inside a cpio entry')
    return b


def extract(pkg, dest):
    with open(pkg, 'rb') as f:
        offset, length = payload_extent(f)
        f.seek(offset)
        s = gzip.GzipFile(fileobj=Bounded(f, length))
        while True:
            hdr = read_exact(s, 76)                     # odc: "070707" and 70 bytes of octal fields
            if hdr[:6] != b'070707':
                sys.exit(f'not an odc cpio header: {hdr[:6]!r}')
            mode = int(hdr[18:24], 8)
            namesize = int(hdr[59:65], 8)
            filesize = int(hdr[65:76], 8)
            name = read_exact(s, namesize)[:-1].decode('utf-8')
            if name == 'TRAILER!!!':
                return
            name = name[2:] if name.startswith('./') else name
            regular = mode & 0o170000 == 0o100000
            if regular and name.startswith(WANTED):
                out = os.path.join(dest, name)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, 'wb') as o:
                    left = filesize
                    while left:
                        b = read_exact(s, min(left, 1 << 20)); o.write(b); left -= len(b)
            else:
                left = filesize
                while left:
                    left -= len(read_exact(s, min(left, 1 << 20)))


def main():
    root = os.path.abspath(sys.argv[1])
    dest = os.path.join(root, '.cache', f'unity-{VERSION}', 'android')
    if all(os.path.isfile(os.path.join(dest, p)) for p in REQUIRED):
        print(f'Unity Android module: already in {dest}')
        return
    pkg = os.path.join(root, '.cache', 'dl', f'unity-android-support-{VERSION}.pkg')
    os.makedirs(os.path.dirname(pkg), exist_ok=True)
    download(pkg)
    tmp = dest + '.part'
    shutil.rmtree(tmp, ignore_errors=True)
    print('unpacking the Unity Android module (reads the whole 2 GB payload)', flush=True)
    extract(pkg, tmp)
    missing = [p for p in REQUIRED if not os.path.isfile(os.path.join(tmp, p))]
    if missing:
        sys.exit(f'the Android module unpacked without {missing[0]}')
    for path, want in CHECKED.items():
        got = digest(os.path.join(tmp, path), 'sha256')
        if got != want:
            sys.exit(f'{path}: expected sha256 {want} but got {got}')
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)
    print(f'Unity Android module: unpacked into {dest}')


if __name__ == '__main__':
    main()
