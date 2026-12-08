"""T#49: every zip has a README.md, so unzipping several zips into one
folder overwrites it. Name the README after its zip instead (D3):
RGI2000-v7.1-G-11_central_europe-README.md, RGI2000-v7.1-G-global-README.md,
RGI2000-v7.1-regions-README.md.
"""
ISSUE = 'T#49'
TITLE = 'README files named after their zip'
SECTION = 'format'
CHANGELOG = """
In RGI 7.0 every zip held a file `README.md`, so unzipping several zips into one folder
overwrote it. In RGI 7.1 the README is named after its zip, e.g.
`RGI2000-v7.1-G-11_central_europe-README.md`.
"""


def apply(build):
    build.set_format('readme_prefixed', True)
    for product, reg in build.items():
        build.log_bulk(product, reg, 'README', 'README.md -> <stem>-README.md', 1)
