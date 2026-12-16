"""Build a platform-specific wheel. PTU, vv and scripter are Linux programs."""
from pathlib import Path
import platform
import runpy
import subprocess
from setuptools import setup, find_packages
from setuptools.command.build_py import build_py
from setuptools.command.bdist_wheel import bdist_wheel

NATIVE = ('ptu', 'vv', 'scripter')


class Build(build_py):
    def run(self):
        if platform.system() != 'Linux' or platform.machine() != 'x86_64':
            raise RuntimeError('This distribution requires Linux x86_64')
        if not all((Path('sciunit2/libexec') / name).is_file() for name in NATIVE):
            subprocess.run(['cmake', '-S', '.', '-B', 'build/native',
                            '-DCMAKE_BUILD_TYPE=Release'], check=True)
            subprocess.run(['cmake', '--build', 'build/native', '--parallel', '4'],
                           check=True)
            for name in NATIVE:
                self.copy_file('build/native/sciunit2/libexec/' + name,
                               'sciunit2/libexec/' + name)
        super().run()


class LinuxWheel(bdist_wheel):
    def finalize_options(self):
        super().finalize_options()
        self.root_is_pure = False

    def get_tag(self):
        return 'py3', 'none', 'linux_x86_64'


setup(
    name='sciunit2',
    version=runpy.run_path('sciunit2/__init__.py')['__version__'],
    description='Sciunit CLI with host-local staging and portable project archives',
    url='https://github.com/radiant-systems-lab/sciunit',
    license='BSD',
    packages=find_packages(include=['sciunit2', 'sciunit2.*']),
    python_requires='>=3.9',
    install_requires=Path('requirements.txt').read_text().splitlines(),
    entry_points={'console_scripts': ['sciunit=sciunit2.cli:main']},
    package_data={'sciunit2.libexec': list(NATIVE),
                  'sciunit2.command.exec_': ['sciunit'],
                  'sciunit2.command.post_install': ['sciunit-completion.*']},
    cmdclass={'build_py': Build, 'bdist_wheel': LinuxWheel},
)
