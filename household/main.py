import events, lists, tasks, chores, money, recipes
from house import app, say
@app.on("GET", "/today")
def today(r):
    """Everything the first page shows, in one go."""
    return {"events": events.db.value, "lists": lists.db.value, "board": tasks.db.value, "chores": chores.db.value, "pots": [{"id": p["id"], "name": p["name"], "sign": p["sign"], "pay": money.settle(money.sums(p))} for p in money.db.value], "recipes": len(recipes.db.value)}
say(); app.run()
