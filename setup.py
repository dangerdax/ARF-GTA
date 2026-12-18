"""Engineering-only wheel for the standalone release layer."""
from setuptools import Extension, setup
from setuptools.command.build_py import build_py

class ReleaseModules(build_py):
    def find_package_modules(self,package,package_dir):
        return [m for m in super().find_package_modules(package,package_dir)
                if m[1] not in {'bench','adaptive_bench','capacity','segment_capacity','segment_ablation','verified_bench','load','test_support'}]

setup(
    name="arf-gta-fusion",
    version="0.1.0a17",
    description="Adaptive Relay Fabric controlled engineering release layer",
    packages=["fusion_release"],
    ext_modules=[Extension("fusion_release._gear",["evaluation/download_fusion/gear.c"],
                           extra_compile_args=["-O3","-Wall","-Wextra"])],
    cmdclass={"build_py":ReleaseModules},
    python_requires=">=3.11,<3.14",
    install_requires=["cryptography==50.0.0","cffi==2.1.1","pycparser==3.0","zstandard==0.25.0"],
    entry_points={"console_scripts":["arf-fusion=fusion_release.cli:main"]},
    classifiers=["Development Status :: 3 - Alpha","Operating System :: POSIX :: Linux"],
    zip_safe=False,
)
