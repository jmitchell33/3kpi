"""Find the items a character's equipment and inventory lines are.

eq and i show an item's name with extra bits that the item's own short may not
have: a state (glowing, unbelievable), a count in braces, a closing period.
A line matches an item when the names are the same ignoring case and spacing.
If none is, the names are compared again with the bracketed bits at the end
taken off both, so "Helmet of Aeonos (transcendent)" still finds
"Helmet of Aeonos".
"""
import re

from . import models

TRAILING = re.compile(r'\s*(\([^()]*\)|\{[^{}]*\}|\[[^\[\]]*\])\s*$')


ARTICLE = re.compile(r'^(the|a|an)\s+')


def normalize(name):
    """Lower case, single spaces, no closing period, no leading the/a/an and no *
    (eq says The Rod of Lordly Might, examine says *Rod of Lordly Might)."""
    name = ' '.join(str(name).split()).lower().lstrip('*').strip()
    name = name[:-1].rstrip() if name.endswith('.') else name
    return ARTICLE.sub('', name)


def base(name):
    """The name with any bracketed bits at the end taken off."""
    name = normalize(name)
    while True:
        cut = TRAILING.sub('', name)
        if cut == name or not cut:
            return name
        name = cut


def index_items():
    """{normalized short: [item ids]} and the same by base name, for every stored item."""
    exact, loose = {}, {}
    for pk, short in models.Item.objects.values_list('id', 'short'):
        exact.setdefault(normalize(short), []).append(pk)
        loose.setdefault(base(short), []).append(pk)
    return exact, loose


def match(name, exact, loose):
    """(item id or None, how many items match). One match links to it, more to a list.

    eq cuts long names off (String of Love and Happiness 2.0 [Beaming Pendant:
    Balangool Arm), so a long enough name that matches nothing whole also
    matches the items whose name starts with it.
    """
    ids = exact.get(normalize(name)) or loose.get(base(name)) or []
    want = normalize(name)
    if not ids and len(want) >= 20:
        ids = sorted({pk for short, pks in exact.items() if short.startswith(want) for pk in pks})
    return (ids[0] if len(ids) == 1 else None), len(ids)
