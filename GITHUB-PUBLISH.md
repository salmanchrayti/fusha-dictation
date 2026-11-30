# GitHub publication and Windows release

This repository is prepared for publication as `SalmanChrayti/fusha-dictation`.

## Publish the source repository

1. Create an empty GitHub repository named `fusha-dictation` under the intended account.
2. Extract this source archive and open PowerShell in the extracted project root.
3. Run:

```powershell
git init
git add .
git commit -m "Prepare Fusha Dictation v1.1.0 Offline release"
git branch -M main
git remote add origin https://github.com/SalmanChrayti/fusha-dictation.git
git push -u origin main
```

## Build Windows installers and portable folders

The workflow `.github/workflows/build.yml` runs on GitHub's Windows runners. It runs the test suites and builds both Lite and Offline editions, including Inno Setup installers and portable folders. After pushing `main`, open the repository's **Actions** tab and inspect the `test-and-build` run. Download the four build artifacts only after the workflow succeeds.

To publish a GitHub Release with the two installers, create and push a version tag:

```powershell
git tag v1.1.0
git push origin v1.1.0
```

The workflow then attaches `FushaDictation-Lite-Setup.exe` and `FushaDictation-Offline-Setup.exe` to the GitHub Release.

## Important release gate

A successful source test run is not proof that the Windows executable works. Before announcing the release, confirm that the Windows workflow succeeds and test both installers on a clean Windows 10/11 x64 machine. The Offline edition downloads the Arabic Moonshine model on first approved use; the model weights are not bundled in the installer.
