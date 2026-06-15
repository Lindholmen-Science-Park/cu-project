# Goteverse Kit Backend

Omniverse Kit application for the Goteverse digital twin (stadium + city). Streams USD scenes to the React web client over WebRTC and handles navigation, interactions, weather, and related runtime services.

This tree is based on NVIDIA’s [kit-app-template](https://github.com/NVIDIA-Omniverse/kit-app-template). **Use the repo-root launch scripts** — they build Kit and the web frontend together:

```bat
startstream.bat              REM dev streaming profile (default scene: main_scene)
startstream_prod.bat         REM production streaming profile
startcomposer.bat            REM Composer (world building)
startcomposer_elevator_test.bat   REM opt-in elevator Composer experiment
```

Kit apps live in `source/apps/` (`younite.usd_viewer_streaming_dev.kit`, `younite.usd_viewer_streaming_base.kit`, `younite.usd_composer.kit`). Extensions are under `source/extensions/younite.*`. USD data and scenes are under `source/data/`.

Agent and contributor docs: `.cursor/rules/project-base.mdc` and `.cursor/rules/topic-index.mdc` at the repository root.

---

## Prerequisites

- Windows 10/11 (primary dev platform) or Linux (Ubuntu 22.04+)
- NVIDIA RTX GPU and a recent NVIDIA driver
- Git and Git LFS
- **Windows C++ builds:** Visual Studio 2019/2022 with **Desktop development with C++** and Windows SDK — see [NVIDIA Windows developer configuration](https://docs.omniverse.nvidia.com/kit/docs/kit-app-template/latest/docs/windows_developer_configuration.html)

---

## Build and launch (this folder only)

If Kit is already configured and you only need to rebuild or launch from here:

**Windows:**

```powershell
.\repo.bat build
.\repo.bat launch
```

**Linux:**

```bash
./repo.sh build
./repo.sh launch
```

For build issues, see the upstream [Usage and Troubleshooting](https://docs.omniverse.nvidia.com/kit/docs/kit-app-template/latest/docs/usage_and_troubleshooting.html) guide.

---

## Upstream Kit SDK resources

- [Kit App Template companion tutorial](https://docs.omniverse.nvidia.com/kit/docs/kit-app-template/latest/docs/intro.html)
- [Kit SDK manual](https://docs.omniverse.nvidia.com/kit/docs/kit-manual/latest/index.html)
- [Streaming configuration (upstream)](https://docs.omniverse.nvidia.com/kit/docs/kit-app-template/latest/docs/kit_app_streaming_config.html)
- [Kit SDK tooling guide (upstream)](https://docs.omniverse.nvidia.com/kit/docs/kit-app-template/latest/docs/kit_app_template_tooling_guide.html)

---

## License

The software and materials are governed by the [NVIDIA Software License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-software-license-agreement/) and the [Product-Specific Terms for NVIDIA Omniverse](https://www.nvidia.com/en-us/agreements/enterprise-software/product-specific-terms-for-omniverse/).
