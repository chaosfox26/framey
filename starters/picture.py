import framey_api as fy

SUN = """
<svg xmlns="http://www.w3.org/2000/svg"
  viewBox="0 0 100 100">
  <circle cx="50" cy="50" r="40" fill="#ffd75e"/>
  <circle cx="38" cy="44" r="4"/>
  <circle cx="62" cy="44" r="4"/>
</svg>
"""


def call(method, arg):
    file = fy.dirs.data / "sun.svg"
    file.write_text(SUN)
    return {"ok": True}
