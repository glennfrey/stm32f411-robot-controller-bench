from setuptools import setup

package_name = "robot_bringup"

setup(
    name=package_name,
    version="0.1.0",
    packages=[package_name],
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", ["launch/robot_bringup.launch.py"]),
        ("share/" + package_name + "/config", ["config/robot_bringup.yaml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Glenn Frey Olamit",
    maintainer_email="gfreyolamit@gmail.com",
    description="ROS 2 serial bridge for the STM32F411 bench robot controller",
    license="Proprietary",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "robot_bridge = robot_bringup.robot_bridge_node:main",
        ],
    },
)
