#!/usr/bin/env python3
"""
Forked from SimpleFlight example
Full auto w/ LED rec on the Dexi 5.
"""

import time
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from dexi_interfaces.srv import FlightCommand, TagNavCommand, LEDRingColor

class dexi5FullAuto(Node):
    def __init__(self):
        super().__init__('dexi5_full_auto')
        
        # Initialize service clients
        self.flight_client = self.create_client(FlightCommand, '/dexi/flight/command')
        self.tag_nav_client = self.create_client(TagNavCommand, '/dexi/tag_nav/command')
        self.led_client = self.create_client(LEDRingColor, '/dexi/led_service/set_led_ring_color')
        
        # Wait for required services
        for client, name in [
            (self.flight_client, '/dexi/flight/command'),
            (self.tag_nav_client, '/dexi/tag_nav/command'),
            (self.led_client, '/dexi/led_service/set_led_ring_color')
        ]:
            if not client.wait_for_service(timeout_sec=10.0):
                raise RuntimeError(f'Service {name} is not available.')
                
        self.flying = False
        self.get_logger().info("DEXI-5 Full Auto node initialized successfully.")

    def _call(self, client, request, name):
        future = client.call_async(request)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()
        if result is None or (hasattr(result, 'success') and not result.success):
            msg = getattr(result, 'message', 'no response') if result else 'no response'
            raise RuntimeError(f"{name} failed: {msg}")
        return result

    def set_led(self, color_name):
        """Set the LED ring color ('yellow', 'red', 'green', 'blue', 'purple', 'orange', 'magenta')."""
        request = LEDRingColor.Request()
        request.color = color_name
        self._call(self.led_client, request, f"LED -> {color_name}")
        self.get_logger().info(f"LED Color updated to: {color_name}")

    def flight(self, command, value=0.0, timeout=30.0, north=0.0, east=0.0, down=0.0, yaw=0.0, check=True):
        request = FlightCommand.Request()
        request.command = command
        request.value = float(value)
        request.north = float(north)
        request.east = float(east)
        request.down = float(down)
        request.yaw = float(yaw)
        request.timeout = float(timeout)

        if command == 'offboard_takeoff':
            self.flying = True

        future = self.flight_client.call_async(request)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()

        if result is None or not result.success:
            message = result.message if result is not None else 'no response'
            self.get_logger().error(f"{command}: FAILED ({message})")
            if check:
                raise RuntimeError(f"{command} failed: {message}")
            return False

        self.get_logger().info(f"{command}: {result.message} ({result.execution_time:.1f} s)")
        if command == 'land':
            self.flying = False
        return True

    def tag_nav(self, command, tag_id, timeout=25.0, hold_s=1.0, forward=0.0, right=0.0):
        request = TagNavCommand.Request()
        request.command = command
        request.tag_id = int(tag_id)
        request.timeout = float(timeout)
        request.hold_s = float(hold_s)
        request.forward = float(forward)
        request.right = float(right)
        
        future = self.tag_nav_client.call_async(request)
        rclpy.spin_until_future_complete(self, future)
        result = future.result()
        
        if result is None or not result.success:
            msg = result.message if result else 'no response'
            raise RuntimeError(f"TagNav {command} on ID {tag_id} failed: {msg}")
        return result

    def center_on_tag(self, tag_id, hold=1.0, timeout=25.0):
        """Center over the tag and hold position with custom logs."""
        self.get_logger().info(f"found tag {tag_id}, now centering")
        result = self.tag_nav('center_on_tag', tag_id, timeout=timeout)
        if hold > 0:
            result = self.tag_nav('hold_on_tag', tag_id, hold_s=hold)
        return result

    def fly_until_tag(self, direction, speed, tag_id, timeout=20.0):
        """Fly level forward until the next tag is seen with custom log."""
        self.get_logger().info(f"approaching tag {tag_id} ")
        forward, right = {'forward': (1, 0), 'backward': (-1, 0), 'right': (0, 1), 'left': (0, -1)}[direction]
        return self.tag_nav('fly_until_tag', tag_id, timeout=timeout, forward=forward * speed, right=right * speed)

    def execute_flight_sequence(self):
        try:
            self.get_logger().info("Starting AVR Phase 1 Full-Auto Sequence (Tags 0 - 6)...")

            # Arm and T/O
            self.flight("arm")
            self.flight("offboard_takeoff", 0.5)
            time.sleep(2.0)

            # Sequence Mapping
            mission_route = [
                (0, 'yellow'),
                (1, 'red'),
                (2, 'green'),
                (3, 'blue'),
                (4, 'purple'),
                (5, 'orange'),
                (6, 'magenta')
            ]

            for i, (tag_id, color) in enumerate(mission_route):
                if i > 0:
                    # Fly forward till next tag detected
                    prev_tag = mission_route[i - 1][0]
                    self.fly_until_tag('forward', 0.5, tag_id)
                else:
                    self.get_logger().info(f"approaching tag {tag_id} ")

                # Center on and reach the tag first
                self.center_on_tag(tag_id, hold=1.0)

                # Update LED color AFTER successfully reaching and seeing the tag
                self.set_led(color)

            # Final Landing at Tag 6 (Magenta LED is active before landing touchdown)
            self.get_logger().info("Executing autonomous landing on Tag 6...")
            self.flight("land", timeout=60.0)

            # Disarm
            self.flight("disarm")
            self.get_logger().info("Flight sequence completed successfully!")

        except RuntimeError as e:
            self.get_logger().error(f"Flight sequence failed: {e}")
            self.emergency_land()

    def emergency_land(self):
        self.get_logger().warn("Executing emergency landing...")
        if self.flying:
            self.flight("land", timeout=60.0, check=False)
        self.flight("disarm", check=False)

def main(args=None):
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    node = dexi5FullAuto()

    try:
        node.execute_flight_sequence()
    except KeyboardInterrupt:
        node.get_logger().info("Interrupted by user")
        node.emergency_land()
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
