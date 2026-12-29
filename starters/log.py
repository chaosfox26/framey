import framey_api as fy


def call(method, arg):
    # You find these lines under "Show the log".
    fy.log.info("Python was here")
    return {"said": "Two lines are in the log"}
