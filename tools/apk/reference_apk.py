"""Take from an earlier MouseDroid APK what build_apk.sh cannot make without files this repository
does not hold (REFERENCE_APK=<apk>):

  stubs <out dir>      the do-nothing libraries of the game's Windows plugins. gen_stubs.py makes
                       them from the game's own assemblies; the names are its STUB list.
  map <out file>       ak_pinvoke_map.txt, the Wwise entry-point table. tools/wwise/pinvoke_map.py
                       makes it from Audiokinetic's Wwise Unity integration.
  unityvk <out dir>    libunityvk.so and libmouselz4.so with their licences: the shader compiler,
                       built by tools/shader-port/native/build_android.sh from the HLSLcc and
                       glslang checkouts in _ref/native, whose commits the repository does not pin.

usage: reference_apk.py <apk> stubs|map|unityvk <out>
"""
import ast, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
LIB = 'lib/arm64-v8a/'


def stub_names():
    """lib<name>.so for every name in gen_stubs.py's STUB set, read without running it."""
    tree = ast.parse(open(os.path.join(ROOT, 'tools', 'stubs', 'gen_stubs.py')).read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'STUB' for t in node.targets):
            return sorted((m if m.startswith('lib') else 'lib' + m) + '.so' for m in ast.literal_eval(node.value))
    sys.exit('no STUB set in tools/stubs/gen_stubs.py')


def take(z, members, out):
    os.makedirs(out, exist_ok=True)
    missing = [m for m in members if m not in z.namelist()]
    if missing:
        sys.exit(f'{z.filename} has no {missing[0]}: not a MouseDroid APK, or one older than this build expects')
    for m in members:
        with open(os.path.join(out, m.rsplit('/', 1)[-1]), 'wb') as f:
            f.write(z.read(m))


def main():
    apk, what, out = sys.argv[1:4]
    z = zipfile.ZipFile(apk)
    if what == 'stubs':
        take(z, [LIB + n for n in stub_names()], out)
    elif what == 'map':
        member = 'assets/ondevice/patcher/ak_pinvoke_map.txt'
        if member not in z.namelist():
            sys.exit(f'{apk} has no {member}')
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, 'wb') as f:
            f.write(z.read(member))
    elif what == 'unityvk':
        take(z, [LIB + 'libunityvk.so', LIB + 'libmouselz4.so'], out)
        take(z, ['assets/licenses/HLSLcc.txt', 'assets/licenses/glslang.txt', 'assets/licenses/lz4.txt'],
             os.path.join(out, 'licenses'))
    else:
        sys.exit(__doc__)
    print(f'{what}: from {apk}')


if __name__ == '__main__':
    main()
