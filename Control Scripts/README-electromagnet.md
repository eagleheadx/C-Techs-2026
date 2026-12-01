


# DEXI-5 electromagnet control

One button commands a wired relay through the Raspberry Pi on the ARK Pi6X Flow. The server listens on the Pi's loopback address. An SSH tunnel lets the Navigator open **http://127.0.0.1:8765/** on the laptop over the same Wi-Fi network as the drone. The interface reports the GPIO command. It has no sensor to confirm that the relay closed or that the magnet is holding a can.

Open **Circuit & build** for the interactive schematic and full build instructions. The guide works on GitHub Pages and on the local controller. On GitHub Pages, share the site URL ending in `#circuit` to open the guide directly.

## 1. Try the page on your laptop

Extract the ZIP and open a terminal in the extracted `dexi-5-magnet` folder. Run:

```sh
python3 magnet_control.py
```

On Windows with Python installed, use `py -3 magnet_control.py` if `python3` is unavailable. Visit **http://127.0.0.1:8765/** and click the button twice. The screen should show **Simulation**, then **ON** and **OFF**. Simulation uses Python's standard library. Press **Ctrl+C** to stop it and free up the port before opening the SSH tunnel in step 4.

## 2. Connect to the DEXI-5 Pi and copy the app

Connect the Navigator's laptop to the same team Wi-Fi network as the onboard Pi. Use the DEXI's configured SSH username and host or Wi-Fi IP address. Find the address in the router's client list or run `hostname -I` from a terminal already connected to the Pi. If SSH is disabled and you have a local Pi terminal, enable the existing SSH service with `sudo systemctl enable --now ssh`. Keep SSH on the team network. Use the Pi's existing login and verify its host key on the first connection.

Run these commands from the directory **containing** the extracted `dexi-5-magnet` folder. Replace `PI_USER` and `PI_HOST` in all commands with your actual username and host or IP.

```sh
scp -r dexi-5-magnet PI_USER@PI_HOST:~/
ssh PI_USER@PI_HOST
```

On the Pi, check that Python and the GPIO backend are available:

```sh
python3 --version
python3 -c "import gpiozero, lgpio"
```

If the import fails on a Debian-based DEXI image with apt, install the packages and repeat the check:

```sh
sudo apt update
sudo apt install python3-gpiozero python3-lgpio
python3 -c "import gpiozero, lgpio"
```

Use the regular Pi account for the app. If live mode reports a GPIO permission error, run `ls -l /dev/gpiochip*` and `id` on the Pi. If the device is assigned to the `gpio` group and the account is missing from it, an administrator can run `sudo usermod -aG gpio PI_USER`. Open a fresh SSH session after that change. If the GPIO line is busy, identify what uses it or pick another verified free Pi GPIO pin and pass its BCM number with `--gpio`. For a non-Debian image, use its supported GPIO Zero and lgpio packages.

## 3. Calibrate and wire the circuit

The GDKEY LM2596 listing specifies 4.0–40 V DC input, 1.25–37 V adjustable output, and 3 A peak. The module needs input headroom above the target output and added airflow or heat dissipation above 15 W. Its onboard input diode provides reverse-polarity protection. Check polarity before power-up.

With the load disconnected, power the converter through its fused input or a current-limited bench source with sufficient input headroom. Adjust the potentiometer to **12.0 V**. The display needs at least 4 V input, and a short press of the button toggles it on or off. Verify the adjustment with a DC multimeter directly across **OUT+ / OUT−**, then switch off before wiring.

Use the GDKEY screw terminals for **IN+ / IN−** and **OUT+ / OUT−**. Seat bare strands or compatible crimp ferrules and tug-test. Keep solder out of clamped wire ends. The **Circuit & build** tab describes the harness gauges, splices, diode orientation, and final tests.

Remove the propellers and disconnect the flight battery before wiring. This mapping assumes the **12 V DIYables wired relay module with its trigger jumper set to HIGH**. The app uses active-high logic. Verify the module behaves that way and that its input is suitable for a 3.3 V GPIO before attaching the signal lead.

| Connection | Destination |
|---|---|
| ARK **Pi GPIO** 6-pin JST-GH, pin **3** (BCM GPIO22) | Relay **IN** |
| ARK **Pi GPIO** 6-pin JST-GH, pin **6** (GND) | Relay **DC−**, shared with the 12 V regulator negative |
| Regulator **+12 V** | Relay **DC+** and **COM** |
| Relay **NO** | Magnet **+** |
| Regulator **−** | Relay **DC−** and magnet **−** |
| Flyback diode across the magnet | Striped end to magnet **+**, other end to magnet **−** |

Use the connector marked **Pi GPIO** and verify connector pin numbering against the board documentation. Leave its 5 V pin unused. On the power side, run the accessory positive wire from the XT60 split through a correctly sized fuse near the split and then to the regulator input. The GDKEY output feeds the relay supply directly and the magnet through the normally open contact. The flight battery can reach **25.2 V**. The relay's normally open contact keeps the magnet disconnected when the relay coil is off.

Start with the magnet disconnected. Verify that the relay remains off through power-on and reboot before using the load. If the relay input floats or turns on while the Pi pin is unclaimed, resolve that startup behavior before connecting the magnet. A compatible input pull-down or interface may be needed.

## 4. Run the Pi app through the SSH tunnel

In the Pi SSH session, start the app as a transient systemd service. The service runs under your Pi account and stays up if the laptop disconnects. It starts only when you run this command and does not restart after a reboot.

```sh
sudo systemd-run --unit=dexi-magnet --collect \
  --property="User=$(id -un)" \
  --property="WorkingDirectory=$HOME/dexi-5-magnet" \
  --setenv=GPIOZERO_PIN_FACTORY=lgpio \
  /usr/bin/python3 magnet_control.py --live
systemctl status dexi-magnet --no-pager
```

If the service fails, read the error with `sudo journalctl -u dexi-magnet -n 30 --no-pager`. In a separate terminal **on the Navigator's laptop**, start the tunnel and leave that terminal open.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 PI_USER@PI_HOST
```

Open **http://127.0.0.1:8765/** on the Navigator's laptop. Use the numeric address exactly as shown. If port 8765 is occupied, use a different number in *both* positions of the SSH forwarding expression, add `--port YOUR_PORT` to the end of the service start command, and use that number in the browser address. Use one operator tab so that the button reflects the operator's latest command.

## 5. Check operation before flight

1. With the propellers off and magnet still disconnected, check for **Live GPIO / OFF** on startup. Use a multimeter to confirm that COM/NO actually opens and closes with the button. Verify that shutdown and reboot return the real relay to off.
2. Disconnect power again, connect the magnet, and repeat the test with a lightweight can resting over a padded surface. Check that the magnet releases on command, and verify the voltage under load and behavior over the longest expected hold.
3. With the can supported, test Wi-Fi loss. A browser or Wi-Fi interruption **does not send an OFF command**. While the app keeps running it holds the last command, avoiding an automatic drop on a brief interruption. If the service stops or the Pi loses power, the relay can release. If the page shows **Unknown**, coordinate with the pilot to set the can down and recheck the relay after reconnecting. Start and stop the app with the can supported. There is no automatic flight or payload feedback in this app.
4. After turning the magnet off and setting the can down, stop the app on the Pi with `sudo systemctl stop dexi-magnet`. A normal app shutdown sends OFF and releases the GPIO. Press **Ctrl+C** in the laptop tunnel terminal to close the tunnel. Start the service and tunnel again for the next session.

Hardware references

- [GDKEY LM2596 module listing](https://www.amazon.com/dp/B0H2J34PM7)
- [TI LM2596 regulator](https://www.ti.com/product/LM2596)

- [ARK Pi6X Flow Pi GPIO pinout](https://docs.px4.io/main/en/flight_controller/ark_pi6x#pi-gpio-6-pin-jst-gh)
- [DIYables 12 V single-channel relay module](https://diyables.io/products/1-channel-12v-relay-module-optocoupler-isolation-high-low-trigger)
- [GPIO Zero output devices](https://gpiozero.readthedocs.io/en/stable/api_output.html)
- [OpenSSH local port forwarding](https://man.openbsd.org/ssh#L)


