"""SRT timecode formatter from MoneyPrinterTurbo (MIT), app/utils/utils.py."""


def time_convert_seconds_to_hmsm(seconds) -> str:
    # Round once to whole milliseconds and derive every field from that value.
    total_milliseconds = int(round(seconds * 1000))
    hours, remainder = divmod(total_milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, milliseconds = divmod(remainder, 1000)
    return "{:02d}:{:02d}:{:02d},{:03d}".format(hours, minutes, seconds, milliseconds)
