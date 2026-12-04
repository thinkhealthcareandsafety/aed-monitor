#!/usr/bin/env python3
"""Bench test for the temperature and humidity sensor (no dashboard, no monitor needed).

  python3 climatetest.py dht22              DHT22 on GPIO22 (physical pin 15)
  python3 climatetest.py dht22 17           DHT22 on another GPIO number
  python3 climatetest.py sht4x              SHT40 on I2C (address 0x44)
  python3 climatetest.py sht3x 69           SHT31 on I2C address 69 (0x45)
Options at the end:  --count N (readings, default 5)   --every S (seconds between readings, default 3)

Stop the monitor first so two programs do not use the pin at the same time:
  sudo systemctl stop aed-monitor        ...and afterwards:   sudo systemctl start aed-monitor
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import climate  # noqa: E402


def main(argv):
    args, opts = [], {"--count": 5, "--every": 3.0}
    i = 0
    while i < len(argv):
        if argv[i] in opts and i + 1 < len(argv):
            opts[argv[i]] = float(argv[i + 1])
            i += 2
        else:
            args.append(argv[i])
            i += 1
    if not args or args[0] not in climate.KINDS:
        print(__doc__)
        return 2
    kind = args[0]
    if kind == "dht22":
        gpio = int(args[1]) if len(args) > 1 else 22
        if gpio in (18, 19, 20, 21):
            print("GPIO%d is used by the I2S microphone. Use another pin." % gpio)
            return 2
        sensor, where = climate.DHT22Sensor(gpio), "DHT22 on GPIO%d" % gpio
    else:
        addr = int(args[1], 0) if len(args) > 1 else 0x44
        sensor, where = climate.I2CSensor(kind, 1, addr), "%s on I2C address 0x%02X" % (kind, addr)
    print("Testing %s, %d reading(s), one every %g s. Press Ctrl+C to stop.\n" % (where, opts["--count"], opts["--every"]))
    good = 0
    for n in range(int(opts["--count"])):
        started = time.time()
        try:
            t, h = sensor.read()
            dp = climate.dew_point(t, h)
            good += 1
            print("%d. OK    temperature %.1f C   humidity %.0f %%   dew point %s" %
                  (n + 1, t, h, "-" if dp is None else "%.1f C" % dp))
        except climate.ClimateError as e:
            print("%d. FAILED %s" % (n + 1, e))
        if n + 1 < opts["--count"]:
            time.sleep(max(0.0, opts["--every"] - (time.time() - started)))
    print("\n%d of %d readings worked." % (good, opts["--count"]))
    if not good:
        print("Nothing worked: check the wiring, the pin, and that the monitor is stopped.")
    return 0 if good else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print("\nStopped.")
