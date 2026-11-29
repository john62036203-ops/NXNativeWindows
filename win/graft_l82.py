#!/usr/bin/env python3
# graft: the author's IPA (kid-with-sword-remake L8.2) with its executable built again from this tree (L8.2's source + a fix), everything else in the IPA kept byte for byte:
# shader libraries, tables, launcher list, fonts, icons, Info.plist, romfs.id. Only Payload/DmIOS.app/DmIOS and the rewritten modules' tables (dm/*.fixups|gates|cuts|obs.tsv) are replaced.
# The launcher is the Windows build's UIKit one (win/ios/Launcher.m): this build has no Swift compiler, so the author's SwiftUI launcher, Mods screen, mic tester and amiibo scan are not in it.
# Usage: python win\graft_l82.py     (NXW_GRAFT_SRC=<the author's IPA>, NXW_GRAFT_OUT=<output IPA>)
import os, plistlib, shutil, subprocess, sys, time, zipfile
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
from pathlib import Path

WIN = Path(__file__).resolve().parent
REPO = WIN.parent
GAME = '0400486024DEC000'
SRC_IPA = Path(os.environ.get('NXW_GRAFT_SRC') or r'C:\Users\john6\Documents\iosgame\OcarinaOfTime-L8.2.ipa')
OUT = Path(os.environ.get('NXW_GRAFT_OUT') or r'C:\Games\OoT\OoT-L8.2-fw1.ipa')
EXEFS = Path(r'C:\Games\OoT\build\extract\v131072\ExeFS')
ROMFS = EXEFS.parent / 'RomFS.img'
WORK = Path(os.environ.get('NXW_GRAFT_WORK') or r'C:\Games\OoT\l82fw_work')
MAIN_WIN = Path(r'D:\nxw\win')
APP = 'Payload/DmIOS.app/'
TABLES = ('.fixups.tsv', '.gates.tsv', '.cuts.tsv', '.obs.tsv')


def t(msg): print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)
def die(msg): t(f'FAIL: {msg}'); sys.exit(1)


def main():
    t(f'tree {REPO}'); t(f'the IPA kept: {SRC_IPA}'); t(f'output {OUT}')
    for p in (SRC_IPA, EXEFS / 'main', ROMFS):
        if not p.exists(): die(f'missing {p}')
    if SRC_IPA.stat().st_size < 1 << 20: die(f'{SRC_IPA} is {SRC_IPA.stat().st_size} bytes: not the IPA')
    free = shutil.disk_usage(OUT.parent).free / 2**30
    t(f'free space on {OUT.drive}: {free:.1f} GB')
    if free < 8: die('need about 8 GB free')
    if not (WIN / 'toolchain.json').exists() and (MAIN_WIN / 'toolchain.json').exists():
        shutil.copy2(MAIN_WIN / 'toolchain.json', WIN / 'toolchain.json'); t('toolchain.json copied from D:\\nxw\\win')

    with zipfile.ZipFile(SRC_IPA) as z:
        names = z.namelist()
        t(f'{len(names)} entries in the IPA')
        for n in names:
            if not n.endswith('/') and (n.count('/') <= 3 or n.startswith(APP + 'msl/')): t(f'  {z.getinfo(n).file_size:>13,}  {"stored" if z.getinfo(n).compress_type == 0 else "deflated"}  {n}')
        if APP + 'DmIOS' not in names: die('no Payload/DmIOS.app/DmIOS in the IPA')
        imgs = [n for n in names if n.startswith(APP + 'msl/') and n.count('/') == 3]
        hdr = (REPO / 'dm/gfx/nvn/dmsh_chain.h').read_text(encoding='utf-8')
        chain = hdr.split('#define DMSH_CHAIN "')[1].split('"')[0]
        if not any(f'b-{chain}' in n for n in names): die(f'the IPA has no shader libraries of this tree\'s chain b-{chain}: {imgs[:5]}')
        t(f'shader chain b-{chain}: in the IPA')
        info = plistlib.loads(z.read(APP + 'Info.plist'))
        bundle = info.get('CFBundleIdentifier') or die('no CFBundleIdentifier')
        t(f'bundle ID {bundle}, version {info.get("CFBundleShortVersionString")}, executable {info.get("CFBundleExecutable")}')
        old_tables = {n[len(APP + 'dm/'):]: z.read(n) for n in names if n.startswith(APP + 'dm/') and n.endswith(TABLES) and n.count('/') == 3}

    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join([str(WIN / 'pyshim')] + [p for p in env.get('PYTHONPATH', '').split(os.pathsep) if p])
    env['PYTHONUTF8'] = '1'
    env['DM_GAME'] = GAME

    patched = WORK / 'patched_v131072'
    if patched.exists(): shutil.rmtree(patched)
    patched.mkdir(parents=True)
    mods = subprocess.run([sys.executable, str(REPO / 'dm/games/game.py'), GAME, 'modules'], env=env, capture_output=True, text=True).stdout.split() or ['main', 'subsdk0', 'sdk']
    for m in mods:
        t(f'rewrite {m} (patch_nso.py)')
        log = WORK / f'rewrite_{m}.log'
        with open(log, 'w', encoding='utf-8') as lf:
            r = subprocess.run([sys.executable, str(REPO / 'dm/tools/patch_nso.py'), str(EXEFS / m), str(patched), m], env=env, stdout=lf, stderr=subprocess.STDOUT)
        if r.returncode: print(log.read_text(encoding='utf-8', errors='replace')[-3000:]); die(f'patch_nso.py {m} exit {r.returncode}')

    exe_dir = WORK / 'exe'
    if exe_dir.exists(): shutil.rmtree(exe_dir)
    benv = dict(env, GAME=GAME, W=str(WORK), PATCHED=str(patched), ROMFS=str(ROMFS), MSL_IOS=str(WORK / 'no_msl'), DM_COPY_ROMFS='NO', DM_SHOW_FPS='1',
                DM_DISPLAY_NAME=str(info.get('CFBundleDisplayName') or info.get('CFBundleName') or 'Ocarina of Time'), DM_APP_VERSION=str(info.get('CFBundleShortVersionString') or '1.0'),
                DM_BUNDLE_ID=bundle, NXW_ENTITLEMENTS='1', NXW_TRUST_MSL='1', DM_PSO_GPUS='none', AOC='', NXW_EXE_ONLY=str(exe_dir), GFXAPI='nvn')
    benv.pop('NXW_BUNDLE_PREFIX', None)
    t('executable build (win/build_app.py, NXW_EXE_ONLY)')
    r = subprocess.run([sys.executable, str(WIN / 'build_app.py'), str(WORK / 'unused.ipa')], env=benv)
    if r.returncode: die(f'build_app.py exit {r.returncode}')
    exe = exe_dir / 'DmIOS'
    if not exe.exists(): die('no executable was made')

    new_tables = {f.name: f.read_bytes() for f in exe_dir.glob('*.tsv')}
    same = [n for n in new_tables if old_tables.get(n) == new_tables[n]]; diff = [n for n in new_tables if n in old_tables and old_tables[n] != new_tables[n]]
    t(f'modules\' tables: {len(same)} the same as the IPA\'s, {len(diff)} differ {diff}, {len([n for n in new_tables if n not in old_tables])} new, {len([n for n in old_tables if n not in new_tables])} only in the IPA')
    if diff: t('[warn] tables that differ mean this dump\'s modules or this tree\'s rewriter are not the ones the IPA was built from; the new ones go in with the new executable')

    part = OUT.with_name(OUT.name + '.part')
    if part.exists(): part.unlink()
    done_exe = False
    with zipfile.ZipFile(SRC_IPA) as zi, zipfile.ZipFile(part, 'w', allowZip64=True) as zo:
        for zin in zi.infolist():
            n = zin.filename
            tab = n[len(APP + 'dm/'):] if n.startswith(APP + 'dm/') else None
            if n == APP + 'DmIOS':
                zn = zipfile.ZipInfo(n, date_time=time.localtime()[:6]); zn.compress_type = zipfile.ZIP_DEFLATED; zn.external_attr = (0o100755 << 16); zn.create_system = 3
                with open(exe, 'rb') as s, zo.open(zn, 'w', force_zip64=True) as d: shutil.copyfileobj(s, d, 16 << 20)
                done_exe = True; continue
            if tab in new_tables:
                zn = zipfile.ZipInfo(n, date_time=zin.date_time); zn.compress_type = zipfile.ZIP_DEFLATED; zn.external_attr = zin.external_attr; zn.create_system = zin.create_system
                zo.writestr(zn, new_tables[tab]); continue
            if n.startswith(APP + '_CodeSignature/') or n == APP + 'embedded.mobileprovision': continue   # a signature of the old executable
            zn = zipfile.ZipInfo(n, date_time=zin.date_time); zn.compress_type = zin.compress_type; zn.external_attr = zin.external_attr; zn.create_system = zin.create_system; zn.extra = b''
            if zin.is_dir(): zo.writestr(zn, b''); continue
            with zi.open(zin) as s, zo.open(zn, 'w', force_zip64=True) as d: shutil.copyfileobj(s, d, 16 << 20)
        for tab, data in new_tables.items():
            if tab not in old_tables: zo.writestr(zipfile.ZipInfo(APP + 'dm/' + tab, date_time=time.localtime()[:6]), data, compress_type=zipfile.ZIP_DEFLATED)
    if not done_exe: die('the executable was not replaced')
    with zipfile.ZipFile(part) as z:
        bad = z.testzip() if part.stat().st_size < (1 << 30) else None
        if bad: die(f'bad entry {bad}')
        if z.getinfo(APP + 'DmIOS').file_size != exe.stat().st_size: die('verify')
    if OUT.exists(): OUT.unlink()
    part.replace(OUT)
    t(f'done: {OUT} ({OUT.stat().st_size / 2**30:.2f} GB): the IPA\'s own files with this tree\'s executable')
    t('ALL DONE')


if __name__ == '__main__':
    main()
