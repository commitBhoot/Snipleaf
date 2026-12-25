import { memo } from 'react'
import type { TokenizerInfo } from '../../engine/types'
import { BarList, Chart, Table } from '../../ui/Chart'

const DAYS = 30
const money = (n: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: n >= 1000 ? 0 : 2 }).format(n)
const read = (s: string) => { const n = Number(s); return s.trim() !== '' && Number.isFinite(n) && n >= 0 ? n : null }

export interface Prices { price: string; requests: string }
export const example: Prices = { price: '4.00', requests: '1000' }

export const Cost = memo(function Cost({ before, after, working, tokenizer, prices, onPrices }: { before: number | null; after: number | null; working: boolean; tokenizer: TokenizerInfo; prices: Prices; onPrices(p: Prices): void }) {
  const p = read(prices.price)
  const r = read(prices.requests)
  const cost = (tokens: number | null) => tokens === null || p === null || r === null ? null : tokens * r * DAYS * p / 1e6
  const [b, a] = [cost(before), cost(after)]
  const show = (n: number | null) => n !== null ? money(n) : working ? 'counting' : 'n/a'
  return (
    <div className="play-cost">
      <div className="play-prices">
        <div>
          <label htmlFor="play-price">Dollars per million input tokens</label>
          <input id="play-price" type="number" inputMode="decimal" min="0" step="0.01" value={prices.price} onChange={e => onPrices({ ...prices, price: e.target.value })} aria-describedby="play-price-hint" aria-invalid={p === null} />
          <p className="hint" id="play-price-hint">An example price. Put in your model's.</p>
        </div>
        <div>
          <label htmlFor="play-requests">Requests per day</label>
          <input id="play-requests" type="number" inputMode="numeric" min="0" step="1" value={prices.requests} onChange={e => onPrices({ ...prices, requests: e.target.value })} aria-invalid={r === null} />
        </div>
      </div>
      <div>
        {p === null || r === null ? <p role="alert">Enter a price and a number of requests, zero or more.</p> : (
          <Chart
            title={`Input cost in ${DAYS} days`}
            note={b !== null && a !== null ? <b aria-live="polite">{a < b ? `${money(b - a)} less` : 'No saving on this text'}</b> : undefined}
            table={<Table head={['Text', `Cost in ${DAYS} days`]} rows={[['Before', show(b)], ['Sent', show(a)]]} />}
          >
            <BarList names={96} room={110} rows={[
              { id: 'before', name: 'Before', bars: [{ series: 'Cost', value: b, text: show(b), color: 'var(--c-other)' }] },
              { id: 'sent', name: 'Sent', bars: [{ series: 'Cost', value: a, text: show(a), color: 'var(--c-ours)' }] },
            ]} />
          </Chart>
        )}
        <p className="hint">Assumes every request looks like this one, counted with {tokenizer.name}. Output tokens and caching discounts are left out.</p>
      </div>
    </div>
  )
})
