import { Link } from '../router'
import PreviewLink from './Preview'

// An item's name from a character's gear. One stored item with that name: a link to it.
// Several (same name, different stats): a link to the list of them. None yet: plain text.
export default function ItemLink({ name, itemId, items }) {
  if (itemId) return <PreviewLink kind="item" id={itemId} to={`/item/${itemId}`} className="item-link">{name}</PreviewLink>
  if (items > 1) {
    return (
      <Link to={`/items?name=${encodeURIComponent(name)}`} className="item-link" title={`${items} versions of this item`}>
        {name} <span className="item-versions">({items})</span>
      </Link>
    )
  }
  return <span className="item-unknown" title="Not on 3kpi yet. apiPostItem adds it">{name}</span>
}
