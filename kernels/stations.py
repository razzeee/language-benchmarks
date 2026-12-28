import sys

stations = {}
with open(sys.argv[1], encoding="ascii") as source:
    for line in source:
        key, reading = line.split(";")
        value = int(reading.replace(".", ""))
        if key not in stations:
            stations[key] = [0, value, value, 0]
        stats = stations[key]
        stats[0] += 1
        stats[1] = min(stats[1], value)
        stats[2] = max(stats[2], value)
        stats[3] += value

for key, (count, low, high, total) in sorted(stations.items()):
    print(key, count, low, high, (2 * total + count) // (2 * count))
