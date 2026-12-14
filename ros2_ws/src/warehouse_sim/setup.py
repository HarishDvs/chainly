from glob import glob

from setuptools import find_packages, setup

PACKAGE = "warehouse_sim"

setup(
    name=PACKAGE,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{PACKAGE}"]),
        (f"share/{PACKAGE}", ["package.xml"]),
        (f"share/{PACKAGE}/config", glob("config/*")),
        (f"share/{PACKAGE}/worlds", glob("worlds/*")),
        (f"share/{PACKAGE}/maps", glob("maps/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Harish",
    description="Warehouse layout, generated Gazebo world, Nav2 map and layout JSON.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={"console_scripts": ["generate = warehouse_sim.generate:main"]},
)
