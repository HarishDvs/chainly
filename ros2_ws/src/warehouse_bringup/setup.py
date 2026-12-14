from glob import glob

from setuptools import find_packages, setup

PACKAGE = "warehouse_bringup"

setup(
    name=PACKAGE,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{PACKAGE}"]),
        (f"share/{PACKAGE}", ["package.xml"]),
        (f"share/{PACKAGE}/launch", glob("launch/*.py")),
        (f"share/{PACKAGE}/config", glob("config/*")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Harish",
    description="Warehouse simulation bringup: Gazebo + N namespaced TurtleBot3 + Nav2.",
    license="MIT",
    tests_require=["pytest"],
    entry_points={"console_scripts": ["smoke_nav = warehouse_bringup.smoke_nav:main"]},
)
