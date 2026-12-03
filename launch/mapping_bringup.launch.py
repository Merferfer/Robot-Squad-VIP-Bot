#!/usr/bin/env python3
"""Physical robot mapping: RF2O odometry, command-only REV bridge, SLAM Toolbox."""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, Command
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    description_share = get_package_share_directory('robot_description')
    lidar_share = get_package_share_directory('sllidar_ros2')
    slam_share = get_package_share_directory('slam_toolbox')
    base = LaunchConfiguration('base_frame')
    lidar_launch = LaunchConfiguration('lidar_launch')
    slam_params = LaunchConfiguration('slam_params_file')

    robot_description = ParameterValue(Command([
        'xacro ', os.path.join(description_share, 'urdf', 'robot.urdf.xacro')
    ]), value_type=str)

    state_publisher = Node(
        package='robot_state_publisher', executable='robot_state_publisher',
        output='screen', parameters=[{'robot_description': robot_description,
                                      'use_sim_time': False}])

    lidar = IncludeLaunchDescription(PythonLaunchDescriptionSource(lidar_launch))

    # RF2O is the only publisher of the real /odom and odom -> base TF.
    rf2o = Node(
        package='rf2o_laser_odometry', executable='rf2o_laser_odometry_node',
        name='rf2o_laser_odometry', output='screen', parameters=[{
            'laser_scan_topic': '/scan', 'odom_topic': '/odom',
            'publish_tf': True, 'base_frame_id': base,
            'odom_frame_id': 'odom', 'init_pose_from_topic': '',
            'freq': 20.0, 'use_sim_time': False,
        }])

    # Compatible with the older bridge as well as a command-only version.
    # Isolate legacy odometry outputs; publish_tf is supported by the old bridge.
    bridge = Node(
        package='rev_motor_bridge', executable='motor_bridge',
        name='motor_bridge', output='screen',
        parameters=[{'publish_tf': False}],
        remappings=[('/odom', '/rev_unused/odom'),
                    ('/tf', '/rev_unused/tf'),
                    ('/tf_static', '/rev_unused/tf_static')])

    # Preserve upstream or custom tuning, but enforce consistent mapping frames.
    configured_slam = RewrittenYaml(
        source_file=slam_params, root_key='',
        param_rewrites={'base_frame': base, 'odom_frame': 'odom',
                        'map_frame': 'map', 'scan_topic': '/scan',
                        'mode': 'mapping', 'use_sim_time': 'false',
                        'transform_publish_period': '0.05'},
        convert_types=True)
    slam = IncludeLaunchDescription(PythonLaunchDescriptionSource(
        os.path.join(slam_share, 'launch', 'online_async_launch.py')),
        launch_arguments={'slam_params_file': configured_slam,
                          'use_sim_time': 'false', 'autostart': 'true'}.items())

    return LaunchDescription([
        DeclareLaunchArgument('base_frame', default_value='base_link'),
        DeclareLaunchArgument('lidar_launch', default_value=os.path.join(
            lidar_share, 'launch', 'view_sllidar_c1_launch.py')),
        DeclareLaunchArgument('slam_params_file', default_value=os.path.join(
            slam_share, 'config', 'mapper_params_online_async.yaml')),
        state_publisher, lidar, bridge,
        # Startup delays are conveniences, not readiness checks.
        TimerAction(period=3.0, actions=[rf2o]),
        TimerAction(period=7.0, actions=[slam]),
    ])
