from glob import glob

from setuptools import find_packages, setup

PACKAGE = "fleet_manager"

setup(
    name=PACKAGE,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{PACKAGE}"]),
        (f"share/{PACKAGE}", ["package.xml"]),
        (f"share/{PACKAGE}/config", glob("config/*")),
        (f"share/{PACKAGE}/launch", glob("launch/*.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Harish",
    description="rclpy fleet manager for the warehouse robots.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={"console_scripts": ["fleet_manager = fleet_manager.node:main",
                                      "fleet_scenario = fleet_manager.scenario:main"]},
)
