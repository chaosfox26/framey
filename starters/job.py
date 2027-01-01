import time

import framey_api as fy


def count(stars):
    for star in range(1, stars + 1):
        time.sleep(0.2)
        fy.progress(star / stars, "Star %d" % star)
    return stars
