#!/usr/bin/env python3
"""ROS 2 Jazzy saved-map navigation for the RF2O + REV robot.

Required arguments: map (absolute YAML path), robot_radius (metres from base_link
 to the farthest physical point of the robot, including wheels and attachments).
Uses the installed Jazzy Nav2 parameter file as a starting point, with robot-
specific overrides. No installed files are edited. No SLAM Toolbox is launched.
"""
import math
import os
import tempfile
from pathlib import Path

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, IncludeLaunchDescription,
                            OpaqueFunction, RegisterEventHandler, TimerAction)
from launch.event_handlers import OnShutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def configure_navigation(context):
    """Validate arguments and adapt the installed Nav2 defaults for this robot."""
    map_path = Path(LaunchConfiguration('map').perform(context)).expanduser().resolve()
    if not map_path.is_file():
        raise RuntimeError(f'Map YAML not found: {map_path}')
    with map_path.open() as stream:
        map_info = yaml.safe_load(stream)
    if not isinstance(map_info, dict) or 'image' not in map_info:
        raise RuntimeError('Map YAML must contain an image entry.')
    image_path = map_path.parent / map_info['image']
    if not image_path.is_file():
        raise RuntimeError(f'Map image not found: {image_path}')
    radius = float(LaunchConfiguration('robot_radius').perform(context))
    if not math.isfinite(radius) or radius <= 0:
        raise RuntimeError('robot_radius must be a positive measured radius in metres.')
    params_path = Path(LaunchConfiguration('params_file').perform(context)).expanduser()
    with params_path.open() as stream:
        config = yaml.safe_load(stream)

    def params(name):
        return config.setdefault(name, {}).setdefault('ros__parameters', {})

    params('amcl').update(base_frame_id='base_link', odom_frame_id='odom',
                         global_frame_id='map', scan_topic='/scan', tf_broadcast=True,
                         set_initial_pose=True, initial_pose={
    'x': 0.0,
    'y': 0.0,
    'z': 0.0,
    'yaw': 0.0
}, robot_model_type='nav2_amcl::DifferentialMotionModel')
    params('map_server').update(yaml_filename=str(map_path), frame_id='map')
    params('bt_navigator').update(robot_base_frame='base_link', global_frame='map', odom_topic='/odom')
    params('behavior_server').update(robot_base_frame='base_link', local_frame='odom',
                                     global_frame='map', max_rotational_vel=0.4,
                                     min_rotational_vel=0.15, rotational_acc_lim=0.8)
    for name, frame in [('local_costmap', 'odom'), ('global_costmap', 'map')]:
        p = config[name][name]['ros__parameters']
        p.pop('footprint', None)  # Use measured circumscribed radius, not TurtleBot geometry.
        p.update(robot_base_frame='base_link', global_frame=frame, robot_radius=radius,
                 footprint_padding=0.02)
        p['inflation_layer']['inflation_radius'] = max(0.7, radius + 0.15)
        for layer in ('obstacle_layer', 'voxel_layer'):
            if layer in p and 'scan' in p[layer]:
                p[layer]['scan']['topic'] = '/scan'
        if name == 'local_costmap':
            p['width'] = p['height'] = max(3, math.ceil(2 * radius + 2))
    controller = params('controller_server')
    controller.update(odom_topic='/odom', controller_frequency=20.0)
    # DWB is available in Jazzy; use modest speeds for the first hardware tests.
    controller['controller_plugins'] = ['FollowPath']
    controller['FollowPath'] = {
        'plugin': 'dwb_core::DWBLocalPlanner',
        'min_vel_x': 0.0, 'max_vel_x': 0.12, 'min_vel_y': 0.0, 'max_vel_y': 0.0,
        'max_vel_theta': 0.4, 'min_speed_xy': 0.0, 'max_speed_xy': 0.12,
        'min_speed_theta': 0.0, 'acc_lim_x': 0.3, 'acc_lim_y': 0.0,
        'acc_lim_theta': 0.8, 'decel_lim_x': -0.3, 'decel_lim_y': 0.0,
        'decel_lim_theta': -0.8, 'vx_samples': 15, 'vy_samples': 1,
        'vtheta_samples': 20, 'sim_time': 1.7, 'linear_granularity': 0.05,
        'angular_granularity': 0.025, 'transform_tolerance': 0.3,
        'xy_goal_tolerance': 0.15, 'trans_stopped_velocity': 0.025,
        'short_circuit_trajectory_evaluation': True, 'stateful': True,
        'critics': ['RotateToGoal', 'Oscillation', 'BaseObstacle', 'GoalAlign',
                    'PathAlign', 'PathDist', 'GoalDist'],
        'BaseObstacle.scale': 0.02, 'PathAlign.scale': 32.0,
        'PathAlign.forward_point_distance': 0.1, 'GoalAlign.scale': 24.0,
        'GoalAlign.forward_point_distance': 0.1, 'PathDist.scale': 32.0,
        'GoalDist.scale': 24.0, 'RotateToGoal.scale': 32.0,
        'RotateToGoal.slowing_factor': 5.0, 'RotateToGoal.lookahead_time': -1.0,
    }
    controller.update(progress_checker_plugins=['progress_checker'], goal_checker_plugins=['general_goal_checker'])
    controller['progress_checker'] = {'plugin': 'nav2_controller::SimpleProgressChecker',
                                      'required_movement_radius': 0.08, 'movement_time_allowance': 15.0}
    controller['general_goal_checker'] = {'plugin': 'nav2_controller::SimpleGoalChecker',
                                          'xy_goal_tolerance': 0.15, 'yaw_goal_tolerance': 0.25,
                                          'stateful': True}
    params('planner_server').setdefault('GridBased', {})['allow_unknown'] = False
    params('waypoint_follower')['stop_on_failure'] = True
    params('velocity_smoother').update(feedback='OPEN_LOOP', odom_topic='/odom',
                                       max_velocity=[0.12, 0.0, 0.4], min_velocity=[-0.08, 0.0, -0.4],
                                       max_accel=[0.3, 0.0, 0.8], max_decel=[-0.3, 0.0, -0.8])
    params('collision_monitor').update(base_frame_id='base_link', odom_frame_id='odom',
                                      cmd_vel_in_topic='cmd_vel_smoothed', cmd_vel_out_topic='cmd_vel')
    params('collision_monitor').setdefault('scan', {}).update(topic='/scan', min_height=-1.0)
    # REV expects geometry_msgs/Twist, not TwistStamped. Jazzy defaults to Twist;
    # explicitly select it on components that support the option.
    for name in ('controller_server', 'behavior_server', 'velocity_smoother', 'collision_monitor'):
        params(name)['enable_stamped_cmd_vel'] = False
    for name in ('amcl', 'map_server', 'bt_navigator', 'controller_server', 'behavior_server',
                 'planner_server', 'smoother_server', 'waypoint_follower', 'velocity_smoother', 'collision_monitor'):
        params(name)['use_sim_time'] = False
    with tempfile.NamedTemporaryFile(mode='w', prefix='rev_nav2_', suffix='.yaml', delete=False) as stream:
        yaml.safe_dump(config, stream, sort_keys=False)
        generated_params = stream.name

    def cleanup(_context):
        Path(generated_params).unlink(missing_ok=True)

    nav2_share = get_package_share_directory('nav2_bringup')
    bringup = IncludeLaunchDescription(PythonLaunchDescriptionSource(
        os.path.join(nav2_share, 'launch', 'bringup_launch.py')),
        launch_arguments={'map': str(map_path), 'params_file': generated_params,
                          'slam': 'False', 'use_sim_time': 'false', 'autostart': 'true',
                          'use_composition': 'False'}.items())
    return [RegisterEventHandler(OnShutdown(on_shutdown=[OpaqueFunction(function=cleanup)])),
            TimerAction(period=7.0, actions=[bringup])]


def generate_launch_description():
    description_share = get_package_share_directory('robot_description')
    lidar_share = get_package_share_directory('sllidar_ros2')
    nav2_share = get_package_share_directory('nav2_bringup')
    robot_description = ParameterValue(Command([
        'xacro ', os.path.join(description_share, 'urdf', 'robot.urdf.xacro')]), value_type=str)
    state_publisher = Node(package='robot_state_publisher', executable='robot_state_publisher',
                           output='screen', parameters=[{'robot_description': robot_description,
                                                         'use_sim_time': False}])
    lidar = IncludeLaunchDescription(PythonLaunchDescriptionSource(LaunchConfiguration('lidar_launch')))
    rf2o = Node(package='rf2o_laser_odometry', executable='rf2o_laser_odometry_node',
                name='rf2o_laser_odometry', output='screen', parameters=[{
                    'laser_scan_topic': '/scan', 'odom_topic': '/odom', 'publish_tf': True,
                    'base_frame_id': 'base_link', 'odom_frame_id': 'odom',
                    'init_pose_from_topic': '', 'freq': 20.0, 'use_sim_time': False}])
    bridge = Node(package='rev_motor_bridge', executable='motor_bridge', name='motor_bridge',
                  output='screen', parameters=[{'publish_tf': False}],
                  remappings=[('/odom', '/rev_unused/odom'), ('/tf', '/rev_unused/tf'),
                              ('/tf_static', '/rev_unused/tf_static')])
    return LaunchDescription([
        DeclareLaunchArgument('map', description='Absolute path to the saved map YAML'),
        DeclareLaunchArgument('robot_radius', description='Measured circumscribed radius in metres'),
        DeclareLaunchArgument('params_file', default_value=os.path.join(nav2_share, 'params', 'nav2_params.yaml')),
        DeclareLaunchArgument('lidar_launch', default_value=os.path.join(lidar_share, 'launch', 'view_sllidar_c1_launch.py')),
        # Validate map and parameters before starting hardware. Delays are not readiness checks.
        OpaqueFunction(function=configure_navigation),
        state_publisher, lidar, bridge, TimerAction(period=3.0, actions=[rf2o]),
    ])
