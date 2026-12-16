"""One-time import: split the old hosted Shape Finder page into the data files this app loads.

usage: python -I tools/import_page.py <saved page index.html> <out dir>

The hosted page was one HTML file with its data inlined. This writes, into <out dir> (outside the repo):
  data.js   the shape catalog (`const DATA=…; const IMGS=[…];`), loaded by ui/index.html
  logo.svg  the header logo
  site.js   `const SITE={…}`: the organization-specific wording the page shows (logo alt text, mug label,
            landing-scene title, stencil-source rows of the guide, the key of the organization's own stencil
            source in DATA.src). Edit it freely; the repo holds none of it.
Also rename the landing scenes' theme message key to `sfTheme` by hand if they still use an older key.
The UI code itself lives in ui/index.html and ui/finder/, and is not regenerated from the old page.
"""
import base64, html, json, os, re, sys


def one(pat, text, what, flags=re.S):
    m = re.search(pat, text, flags)
    if not m:
        sys.exit(f'import_page: could not find {what}')
    return m


def main(src, out):
    t = open(src, encoding='utf-8').read()
    os.makedirs(out, exist_ok=True)

    data = one(r'^const DATA=.*?;$', t, 'DATA', re.M).group(0)
    imgs = one(r'^const IMGS=\[.*?\];$', t, 'IMGS', re.M).group(0)
    with open(os.path.join(out, 'data.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(data + '\n' + imgs + '\n')

    logo = one(r'<div class="brand"><img src="data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)" alt="([^"]*)"', t, 'logo')
    with open(os.path.join(out, 'logo.svg'), 'wb') as f:
        f.write(base64.b64decode(logo.group(1)))

    mug = re.findall(r'lab\("([^"]+)"\)', t)
    scene = one(r'<iframe class="mugscene"[^>]*title="([^"]*)"', t, 'scene title').group(1)
    pending = one(r'stencils \(([^)]*)\) are still being extracted', t, 'pending note').group(1)
    rows = one(r'<tr><td>Cable · Controllers.*?</tr>\s*(.*?)\s*<tr><td>My Shapes', t, 'guide rows').group(1)
    own = one(r'st\.src==="(\w+)"\?', t, 'own stencil source key').group(1)
    site = {
        'ownSource': own,
        'brandAlt': html.unescape(logo.group(2)),
        'mugLines': mug[:2],
        'sceneTitle': html.unescape(scene),
        'pendingSource': pending,
        'stencilRows': rows,
    }
    with open(os.path.join(out, 'site.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('const SITE=' + json.dumps(site, ensure_ascii=False, indent=1) + ';\n')
    print('wrote data.js, logo.svg, site.js to', out)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
