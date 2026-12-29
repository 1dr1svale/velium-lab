# Tools

This folder is empty until the first-time setup has run. The toolchain is not shipped with
Velium: every tool is downloaded on your machine from its official source, at the versions
pinned in `Setup/manifest.txt` and `Setup/extras.txt`.

Install it by telling your agent "Setup Velium", or by running `setup.cmd` (or
`bash Setup/setup.sh`) from the Velium folder. Expect about 2 GB of downloads and 5 GB on
disk. `bash Setup/setup.sh --check` lists what is installed and what is missing.

Do not edit anything here by hand: re-run the setup instead.
