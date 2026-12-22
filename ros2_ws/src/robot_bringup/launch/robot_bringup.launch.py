from pathlib import Path

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    package_dir = Path(__file__).resolve().parents[1]
    return LaunchDescription([
        Node(
            package="robot_bringup",
            executable="robot_bridge",
            name="robot_bridge",
            parameters=[str(package_dir / "config" / "robot_bringup.yaml")],
            output="screen",
        )
    ])
