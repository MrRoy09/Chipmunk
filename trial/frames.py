"""Scripts for trial/frames_tb.sv."""


def script(*messages):
    """messages: (bytes, us to wait after them)"""
    return {"script": [n for data, us in messages for n in (len(data), *data, us)] + [0xFFFF]}
