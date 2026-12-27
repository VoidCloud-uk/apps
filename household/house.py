"""What the parts of Household share: one app, and one set of lines for the home page of VoidCloud."""
from kit import App, glance
app, parts = App("Household"), []
def say(): glance([x for f in parts for x in f()])
def on_home(db, today): parts.append(today); db.after = say
