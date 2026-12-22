# Templates

```bash
python -m mobix new myapp             # blank: home, profile and settings with theme switches
python -m mobix new myshop --template shop  # a store that looks finished from the first minute
python -m mobix new money -t finance --theme soft --color teal  # any template in any look
python -m mobix templates             # see them all
```

| Template | What you get | Look |
|---|---|---|
| `blank` (default) | Home with a welcome banner, profile, settings with light/dark, language and a live theme picker | clean, indigo |
| `shop` | Search, banner carousel, category chips, product grid, product page with a flying picture, cart with steppers, checkout (login required), orders, profile | clean, orange |
| `chat` | Online contacts, chats with unread badges, chat bubbles, typing dots, replies from your server (`CHAT_API_URL`) or a demo bot | soft, blue |
| `finance` | Balance card, quick actions, weekly spending chart, donut by category, budgets with progress bars, transactions, add an expense | glass, violet |
| `news` | Top stories carousel, topics, article page, bookmarks; the feed loads with a skeleton (`ui.Deferred`) | clean, rose |
| `notes` | Notes with a detail screen | soft, amber |
| `todo` | Tasks with priorities and All / Active / Done tabs | clean, teal |
| `crud` | A contacts book: list, search, create, edit, delete with a ModelForm | material, indigo |

Every template is English with Uzbek and Russian translations, works in light and dark mode, and is tested on every push. Pictures are drawn (`ui.Cover`) until you add real photos.

![Shop product page](phone-shop-product.png){ width="260" } ![Finance statistics](phone-finance-stats.png){ width="260" }
