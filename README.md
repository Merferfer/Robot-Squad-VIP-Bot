# Robot-Squad-VIP-Bot
The JMU 'Robot Squad' Capstone robot project for assisting navigation for visually impaired persons

# Overall Functions
The intent of this project is to create a physical robot which will guide a user around an indoor space such as a mall or school building. The interfaces include a handle with haptic feedback, a microphone/ speaker for audio I/O, and a touchscreen for settings control. 
## Core technologies
This autonomous robot will implement a Slamtec C1 lidar for prototyping. Future plans include an upgrade to the S1 for higher mapping + navigation resolution, which will allow for smoother navigation around indoor spaces. The movement will be powered by 4 DC brushless motors. The UX utilizes Ollama for processing commands. A 24V battery powers the robot, and recharges automatically by docking at a station with POGO pins to transmit power. To tie everything together, a laptop running Ubuntu 24.02 and ROS 2 Jazzy Jalisco will manage each node. Included in this repository are the custom nodes that allow for communication between certain custom devices, such as the motors and the UX.

Installation guides will be provided upon final prototyping.

--------------------------------------
Here are some commands to bring up mapping + navigation:

mapping bringup command:
ros2 launch ~/ros2_ws/launch/mapping_bringup.launch.py

save completed map:
ros2 run nav2_map_server map_saver_cli \
-f ~/ros2_ws/maps/indoor_map
** run this in a new terminal **

nav bringup command:
ros2 launch ~/ros2_ws/launch/navigation_bringup.launch.py map:=$HOME/ros2_ws/maps/indoor_map.yaml robot_radius:=0.30
** close the first window that pops up, and run the command below this to open the correct window **

rviz2 command:
LIBGL_ALWAYS_SOFTWARE=1 rviz2 -d $(ros2 pkg prefix --share nav2_bringup)/rviz/nav2_default_view.rviz
** you can remove the part that says "LIBGL_ALWAYS_SOFTWARE=1" thats just for alex's computer to not glitch"

troubleshooting if there is no robot movement:
check if there are extra tcp ports open:
 ss -tnp | grep ':9000'
 
kill extra ports:
pkill -KILL -x motor_bridge

kill daemons:
ros2 daemon kill

start deaemons:
ros2 daemon start
ros2 node list
