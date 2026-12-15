/* HAFrank dashboardkaart. Wordt automatisch geladen door de integratie.
 *
 * type: custom:hafrank-card
 * show: [month, day, split, year, prices, live]   # optioneel, standaard alles
 * title: Frank Energie            # optioneel
 *
 * Ook in te stellen met de kaarteditor van Home Assistant (vinkjes per onderdeel).
 */
// Onderdelen in de volgorde waarin ze op de kaart staan.
const PARTS = [
  ['month', 'Deze maand bij Frank (verwacht, werkelijk, verschil)'],
  ['day', 'Dag bij Frank (verwacht, werkelijk, verschil)'],
  ['split', 'Verdeling stroom, gas en teruglevering (maand en dag)'],
  ['chart', 'Ontwikkeling: verschil per dag en per maand (grafiek)'],
  ['year', 'Contractjaar en jaarafrekening'],
  ['ere', "Joulo: ERE's uit thuisladen (uitbetaald, te ontvangen, per maand en kwartaal)"],
  ['prices', 'Stroomprijs per kwartier (grafiek en goedkoopste uren)'],
  ['live', 'Vandaag: schatting van je P1-meter'],
];
// Oude namen blijven werken.
const ALIASES = { account: ['month', 'day', 'split'] };
const CSS = `
:host{--up:#e57373;--cheap:#43a047;--mid:var(--disabled-text-color,#9e9e9e);--dear:#ef6c00;--pri:var(--primary-color,#03a9f4)}
ha-card{padding:16px}
h2{margin:0;font-size:16px;font-weight:500;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}
h2 small,.sub{font-weight:400;color:var(--secondary-text-color);font-size:13px}
section+section,[data-part]+[data-part]{border-top:1px solid var(--divider-color);margin-top:16px;padding-top:16px}
.tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:10px 0 4px}
.tiles div{background:var(--secondary-background-color);border-radius:12px;padding:10px 6px;text-align:center;display:flex;flex-direction:column;gap:2px}
.tiles span{font-size:13px;color:var(--secondary-text-color)}
.tiles b{font-size:20px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.tiles small{font-size:11px}
.devchart{width:100%;height:auto;margin-top:8px;overflow:visible}
.devchart text{font-size:9px;fill:var(--secondary-text-color)}
.kv.dev{font-size:15px}.arrow{font-weight:700;margin-right:6px}
.kv.pick{background:var(--secondary-background-color);border-radius:8px;padding:8px 10px}
.tabs.seg{display:grid;grid-template-columns:1fr 1fr;margin-top:12px}
.qgrid{display:grid;grid-template-columns:1.2fr 1fr 1fr 1fr;gap:3px 8px;font-size:13px;margin-top:4px;font-variant-numeric:tabular-nums}
.qgrid span:nth-child(4n+2),.qgrid span:nth-child(4n+3),.qgrid span:nth-child(4n){text-align:right}
.qgrid span:nth-child(-n+4){color:var(--secondary-text-color);font-size:12px}
.badge.est{background:var(--mid);font-size:11px;padding:1px 8px}
.tiles .diff.back{background:var(--cheap);color:#fff}.tiles .diff.extra{background:var(--dear);color:#fff}
.tiles .diff.back span,.tiles .diff.extra span{color:inherit;opacity:.85}
@media (max-width:380px){.tiles b{font-size:16px}}
.now{display:flex;gap:12px 24px;flex-wrap:wrap;align-items:flex-end;margin:10px 0 4px}
.big{font-size:40px;line-height:1;font-weight:500}
.big sub{font-size:14px;font-weight:400;color:var(--secondary-text-color);vertical-align:baseline;margin-left:3px}
.badge{display:inline-block;padding:2px 10px;border-radius:99px;font-size:13px;font-weight:500;color:#fff}
.stat{display:flex;gap:18px;flex-wrap:wrap}
.stat div{font-size:12px;color:var(--secondary-text-color)}.stat b{display:block;font-size:15px;color:var(--primary-text-color);font-weight:500}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 4px}
button{font:inherit;font-size:13px;min-height:32px;padding:4px 12px;border-radius:16px;border:1px solid var(--divider-color);background:transparent;color:var(--primary-text-color);cursor:pointer}
button[aria-pressed=true]{background:var(--pri);border-color:var(--pri);color:var(--text-primary-color,#fff)}
.chart{position:relative}
svg{display:block;width:100%;height:200px}
.tip{position:absolute;pointer-events:none;background:var(--primary-text-color);color:var(--card-background-color);font-size:12px;padding:4px 8px;border-radius:6px;white-space:nowrap;transform:translate(-50%,-115%);display:none}
.empty[hidden]{display:none}
.empty{height:200px;display:grid;place-items:center;text-align:center;color:var(--secondary-text-color);border:1px dashed var(--divider-color);border-radius:8px}
.blocks{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin-top:10px}
.blocks div{background:var(--secondary-background-color);border-radius:8px;padding:8px 10px;font-size:12px;color:var(--secondary-text-color)}
.blocks b{display:block;color:var(--primary-text-color);font-size:15px;font-weight:500}
.saldo{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin:8px 0}
.row{display:grid;grid-template-columns:8em minmax(0,1fr) 5.5em;gap:10px;align-items:center;font-size:14px;margin:6px 0}
.row small{color:var(--secondary-text-color)}
.bar{height:10px;background:var(--secondary-background-color);border-radius:5px;overflow:hidden}
.bar span{display:block;height:100%;border-radius:5px}
.row em{font-style:normal;text-align:right;font-variant-numeric:tabular-nums}
.kv{display:grid;grid-template-columns:1fr auto;gap:4px 12px;font-size:14px;margin-top:8px}
.kv span:nth-child(even){text-align:right;font-variant-numeric:tabular-nums}
.note{font-size:12px;color:var(--secondary-text-color);margin-top:8px}
`;

const eur = (v, d = 2) => (v == null || isNaN(v) ? '–' : '€ ' + Number(v).toFixed(d).replace('.', ','));
const num = (v, d = 1) => (v == null || isNaN(v) ? '–' : Number(v).toFixed(d).replace('.', ','));
const hm = (iso) => new Date(iso).toLocaleTimeString('nl-NL', { hour: '2-digit', minute: '2-digit' });
const signed = (v) => (v == null || isNaN(v) ? '–' : (v < 0 ? '− ' : '+ ') + eur(Math.abs(v)));
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

class HAFrankCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this.st = { day: 'today', mode: 'all', dev: 'month', sel: null };
    this._sig = '';
  }

  static getStubConfig() {
    return {};
  }

  // Kaarteditor: een vinkje per onderdeel.
  static getConfigForm() {
    return {
      schema: [
        { name: 'title', selector: { text: {} } },
        { name: 'show', selector: { select: { multiple: true, mode: 'list', options: PARTS.map(([value, label]) => ({ value, label })) } } },
      ],
      computeLabel: (s) => ({ title: 'Titel van de prijsgrafiek (optioneel)', show: 'Wat wil je zien? (niets aangevinkt = alles)' })[s.name],
    };
  }

  setConfig(config) {
    this.config = config || {};
  }

  getCardSize() {
    return 8;
  }

  set hass(hass) {
    this._hass = hass;
    const ents = {};
    for (const s of Object.values(hass.states)) {
      const role = s.attributes && s.attributes.hafrank;
      if (role && !ents[role]) ents[role] = s;
    }
    this.e = ents;
    // Live-sensoren: alleen bij een nieuwe waarde. Overige: ook bij nieuwe attributen
    // (bijvoorbeeld de prijzen van morgen die rond 13:00 binnenkomen).
    const sig = Object.entries(ents)
      .map(([role, s]) => s.entity_id + s.state + (role.startsWith('live_') ? '' : s.last_updated))
      .join('|');
    if (sig !== this._sig) {
      this._sig = sig;
      this.render();
    }
  }

  val(role) {
    const s = this.e[role];
    if (!s || s.state === 'unknown' || s.state === 'unavailable') return null;
    const n = Number(s.state);
    return isNaN(n) ? s.state : n;
  }

  show(part) {
    const want = this.config.show;
    if (!Array.isArray(want) || !want.length) return true;
    return want.some((w) => w === part || (ALIASES[w] || []).includes(part));
  }

  render() {
    // De kaart wordt één keer opgebouwd; daarna worden alleen de delen vervangen
    // die echt veranderd zijn. Zo knippert of verspringt het dashboard niet.
    if (!this._card) {
      this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card></ha-card>`;
      this._card = this.shadowRoot.querySelector('ha-card');
      this._parts = {};
      this._card.addEventListener('click', (ev) => {
        const bar = ev.target.closest && ev.target.closest('[data-sel]');
        if (bar) {
          this.st.sel = this.st.sel === bar.dataset.sel ? null : bar.dataset.sel;
          this.render();
          return;
        }
        const b = ev.target.closest && ev.target.closest('button[data-k]');
        if (!b) return;
        this.st[b.dataset.k] = b.dataset.v;
        if (b.dataset.k === 'dev') this.st.sel = null;
        this.render();
      });
    }
    const price = this.e.electricity_price;
    const parts = [];
    if (!price) {
      parts.push(['empty', `<h2>${esc(this.config.title || 'Frank Energie')}</h2><p class="note">Geen HAFrank-sensoren gevonden. Is de integratie ingesteld?</p>`]);
    } else {
      if (this.e.account_month_difference) {
        if (this.show('month')) parts.push(['month', this.monthHtml()]);
        if (this.show('day') || this.show('split')) parts.push(['day', this.dayHtml()]);
        if (this.show('chart')) parts.push(['chart', this.devHtml()]);
        const year = this.yearHtml();
        if (year) parts.push(['year', year]);
      }
      if (this.e.ere_year && this.show('ere')) parts.push(['ere', this.ereHtml()]);
      if (this.show('prices')) parts.push(['prices', this.pricesHtml(price)]);
      if (this.e.live_today_net && this.show('live')) parts.push(['live', this.liveHtml()]);
    }
    const keys = parts.map(([k]) => k).join(',');
    if (keys !== this._keys) {
      // Andere indeling (bijv. eerste keer): containers opnieuw aanmaken.
      this._keys = keys;
      this._card.innerHTML = parts.map(([k]) => `<div data-part="${k}"></div>`).join('');
      this._parts = {};
    }
    let pricesChanged = false;
    for (const [k, html] of parts) {
      if (this._parts[k] === html) continue;
      this._parts[k] = html;
      this._card.querySelector(`[data-part="${k}"]`).innerHTML = html;
      if (k === 'prices') pricesChanged = true;
    }
    if (pricesChanged) {
      this.observe();
      this._chartSig = null;
    }
    this.draw();
  }

  pricesHtml(price) {
    const a = price.attributes;
    const today = a.prices_today || [];
    const lvl = a.level || 'normaal';
    const color = { goedkoop: 'var(--cheap)', duur: 'var(--dear)' }[lvl] || 'var(--mid)';
    const v = Number(price.state);
    const cheaper = today.filter((p) => p[1] < v).length;
    const blocks = [
      ['Goedkoopste uur', this.e.cheapest_hour],
      ['Goedkoopste 2 uur', this.e.cheapest_2_hours],
    ]
      .filter(([, s]) => s && s.state && s.state !== 'unknown')
      .map(([k, s]) => `<div>${k}<b>${hm(s.state)}</b>${eur(s.attributes.average_price, 3)} /kWh</div>`);
    const gas = this.val('gas_price');
    if (gas != null) blocks.push(`<div>Gas nu<b>${eur(gas, 3)}</b>per m³</div>`);
    const feed = this.val('feed_in_price');
    if (feed != null) blocks.push(`<div>Teruglevering nu<b>${eur(feed, 3)}</b>per kWh</div>`);
    return `<section>
      <h2>${esc(this.config.title || 'Stroomprijs per kwartier')}<small>${new Date().toLocaleDateString('nl-NL', { weekday: 'short', day: 'numeric', month: 'short' })}</small></h2>
      <div class="now">
        <div class="big">${eur(v, 3)}<sub>/kWh</sub></div>
        <div><span class="badge" style="background:${color}">${lvl[0].toUpperCase() + lvl.slice(1)}</span>
          <div class="sub" style="margin-top:4px">${today.length ? `Duurder dan ${Math.round((cheaper / today.length) * 100)}% van vandaag` : ''}</div></div>
        <div class="stat"><div>Laagste<b>${eur(this.val('price_min'), 3)}</b></div><div>Hoogste<b>${eur(this.val('price_max'), 3)}</b></div><div>Gemiddeld<b>${eur(this.val('price_avg'), 3)}</b></div></div>
      </div>
      <div class="tabs">
        <button data-k="day" data-v="today" aria-pressed="${this.st.day === 'today'}">Vandaag</button>
        <button data-k="day" data-v="tomorrow" aria-pressed="${this.st.day === 'tomorrow'}">Morgen</button>
        <span style="flex:1"></span>
        <button data-k="mode" data-v="all" aria-pressed="${this.st.mode === 'all'}">All-in</button>
        <button data-k="mode" data-v="market" aria-pressed="${this.st.mode === 'market'}">Kaal</button>
      </div>
      <div class="chart"><svg></svg><div class="tip"></div></div>
      <div class="empty" hidden>De prijzen voor morgen verschijnen rond 13:00.</div>
      <div class="blocks">${blocks.join('')}</div>
    </section>`;
  }

  rows(items) {
    const mx = Math.max(0.001, ...items.map((r) => r[1] || 0));
    return items
      .filter((r) => r[1] != null)
      .map(
        ([k, amount, unit, money, sign, color]) =>
          `<div class="row"><span>${k}<br><small>${num(amount, unit === 'm³' ? 2 : 1)} ${unit}</small></span><div class="bar"><span style="width:${((amount || 0) / mx) * 100}%;background:${color}"></span></div><em>${sign} ${eur(money)}</em></div>`
      )
      .join('');
  }

  // Live: wat je verbruik kost (min teruglevering). Dat is geen bijbetalen of terugkrijgen;
  // dat zie je bij 'Deze maand bij Frank' (werkelijk tegenover verwacht).
  saldoHtml(net) {
    if (net == null) return '';
    const earn = net > 0;
    return `<div class="saldo"><span class="big">${eur(Math.abs(net))}</span><span class="badge" style="background:${earn ? 'var(--cheap)' : 'var(--mid)'}">${earn ? 'opbrengst' : 'kosten'}</span></div>`;
  }

  // Vandaag heeft Frank nog niet: schatting uit de P1-meter × kwartierprijs.
  // Verwacht = Frank's maandverwachting gedeeld door het aantal dagen van de maand.
  liveHtml() {
    const g = (k) => this.val(`live_today_${k}`);
    const upd = this.e.live_today_net?.attributes.updated;
    const net = g('net');
    const costs = net == null ? null : -net;
    const month = this.val('account_expected_costs_month');
    const now = new Date();
    const days = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
    // Naar rato van het deel van de dag dat voorbij is, anders lijkt het 's ochtends altijd mee te vallen.
    const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const part = Math.min(1, Math.max(0, (now - midnight) / 864e5));
    const expected = month == null ? null : (month / days) * part;
    const top =
      expected != null && costs != null
        ? this.tilesHtml(expected, costs, costs - expected, { approx: true, expectedLabel: 'Verwacht tot nu', actualLabel: 'Schatting' })
        : `<div class="saldo"><span class="big">${eur(Math.abs(net))}</span><span class="badge" style="background:${net > 0 ? 'var(--cheap)' : 'var(--mid)'}">${net > 0 ? 'opbrengst' : 'kosten'}</span></div>`;
    return `<section>
      <h2>Vandaag<small><span class="badge est">schatting</span></small></h2>
      ${net == null ? '' : top}
      ${this.rows([
        ['Stroom', g('import_kwh'), 'kWh', g('import_cost'), '−', 'var(--dear)'],
        ['Teruglevering', g('export_kwh'), 'kWh', g('export_revenue'), '+', 'var(--cheap)'],
        ['Gas', g('gas_m3'), 'm³', g('gas_cost'), '−', 'var(--mid)'],
      ])}
      <div class="note">Schatting: je P1-meter × kwartierprijs (met btw en energiebelasting), zonder vaste kosten en vermindering energiebelasting.${expected != null ? ' Verwacht tot nu = Frank\'s maandverwachting per dag, naar rato van hoe laat het is.' : ''} Frank's eigen cijfers volgen morgen.${upd ? ' Bijgewerkt ' + hm(upd) + '.' : ''}</div>
      ${!this.e.live_today_gas_m3 && this.e.account_yesterday_gas_m3 ? `<div class="note"><b>Gas ontbreekt:</b> kies je gasmeter via Instellingen → Apparaten en diensten → HAFrank → Configureren → Meters.</div>` : ''}
    </section>`;
  }

  // Drie tegels zoals in de Frank-app: Verwacht, Werkelijk en Verschil.
  tilesHtml(expected, actual, diff, opts = {}) {
    const back = diff != null && diff <= 0;
    const ap = opts.approx ? '≈ ' : '';
    const cls = diff == null ? '' : back ? ' back' : ' extra';
    const words = opts.approx ? ['lager dan verwacht', 'hoger dan verwacht'] : ['je krijgt terug', 'je betaalt bij'];
    const label = diff == null ? '' : `<small>${back ? words[0] : words[1]}</small>`;
    return `<div class="tiles">
      <div><span>${opts.expectedLabel || 'Verwacht'}</span><b>${ap}${eur(expected)}</b></div>
      <div><span>${opts.actualLabel || 'Werkelijk'}</span><b>${ap}${eur(actual)}</b></div>
      <div class="diff${cls}"><span>Verschil</span><b>${diff == null ? '–' : ap + (diff < 0 ? '−' : '+') + ' ' + eur(Math.abs(diff))}</b>${label}</div>
    </div>`;
  }

  monthHtml() {
    const v = (k) => this.val('account_' + k);
    const reading = this.e.account_month_difference?.attributes.last_meter_reading;
    const until = reading ? new Date(reading).toLocaleDateString('nl-NL', { day: 'numeric', month: 'long' }) : 'de laatste meterstand';
    return `<section>
      <h2>Deze maand bij Frank<small>Overzicht t/m ${until}</small></h2>
      ${this.tilesHtml(v('expected_costs_until_reading'), v('actual_costs_until_reading'), v('month_difference'))}
      <div class="kv">
        <span>Prognose verschil einde maand</span><span>${signed(v('month_forecast'))}</span>
        <span>Termijnfactuur deze maand</span><span>${eur(v('current_invoice'))}</span>
        <span>Vorige factuur</span><span>${eur(v('previous_invoice'))}</span>
      </div>
      ${this.show('split') ? this.splitHtml('month') : ''}
      <div class="note">Het verschil wordt twee maanden later met je factuur verrekend.</div>
    </section>`;
  }

  dayHtml() {
    const s = this.e.account_day_difference;
    const a = s?.attributes || {};
    const v = (k) => this.val('account_' + k);
    const day = a.day_date ? new Date(a.day_date).toLocaleDateString('nl-NL', { weekday: 'short', day: 'numeric', month: 'long' }) : 'Gisteren';
    const title = day.charAt(0).toUpperCase() + day.slice(1);
    const diff = v('day_difference');
    let top = '';
    if (this.show('day')) {
      top =
        diff != null
          ? this.tilesHtml(a.day_expected, a.day_actual, diff)
          : `<div class="note">Verwacht, werkelijk en verschil per dag zie je vanaf morgen: HAFrank moet de stand van Frank daarvoor twee dagen achter elkaar zien.</div>`;
    }
    return `<section><h2>${title}<small>volgens Frank</small></h2>
      ${top}
      ${this.show('split') ? this.splitHtml('yesterday') : ''}
      ${this.yesterdayCheck()}</section>`;
  }

  // Verdeling van de dag: verbruik per soort en ongeveer welk deel van de kosten.
  // Het bedrag zelf is Frank's 'Werkelijk' hierboven (met vaste kosten en belastingen).
  splitHtml(period) {
    const v = (k) => this.val('account_' + k);
    // Maand: kosten staan als attribuut op de verbruikssensoren.
    const c = (k, kind) => (period === 'month' ? this.e[`account_month_${k}`]?.attributes[`month_${kind}`] ?? null : v(`yesterday_${kind}`));
    const items = [
      ['Stroom', v(`${period}_import_kwh`), 'kWh', c('import_kwh', 'import_cost'), 'var(--dear)'],
      ['Gas', v(`${period}_gas_m3`), 'm³', c('gas_m3', 'gas_cost'), 'var(--mid)'],
      ['Teruglevering', v(`${period}_export_kwh`), 'kWh', c('export_kwh', 'export_revenue'), 'var(--cheap)'],
    ].filter((r) => r[1] != null);
    if (!items.length) return '';
    const costs = items.filter((r) => r[0] !== 'Teruglevering').reduce((t, r) => t + (r[3] || 0), 0);
    const share = (r) => (costs > 0 && r[3] != null ? (r[0] === 'Teruglevering' ? -r[3] : r[3]) / costs : null);
    const rows = items
      .map((r) => {
        const sh = share(r);
        const pct = sh == null ? '–' : Math.abs(sh) < 0.01 ? '< 1%' : (sh < 0 ? '−' : '') + '±' + Math.round(Math.abs(sh) * 100) + '%';
        const w = sh == null ? 0 : Math.min(100, Math.abs(sh) * 100);
        return `<div class="row"><span>${r[0]}<br><small>${num(r[1], r[2] === 'm³' ? 2 : 1)} ${r[2]}</small></span><div class="bar"><span style="width:${w}%;background:${r[4]}"></span></div><em>${pct}</em></div>`;
      })
      .join('');
    return `<div class="sub" style="margin-top:12px">Verdeling van de kosten (indicatief)</div>${rows}
      <div class="note">Verbruik volgens Frank. Het totaal is Frank's 'Werkelijk' ${period === 'month' ? 'van deze maand' : 'van deze dag'}; daar zitten ook vaste kosten, netbeheer en belastingen in.</div>`;
  }

  yesterdayCheck() {
    const s = this.e.account_yesterday_import_kwh;
    if (!s) return '';
    const hrs = s.attributes.hours_with_data;
    const lines = [];
    if (s.attributes.complete === false) {
      lines.push(`<b>Nog onvolledig:</b> Frank heeft ${hrs ?? 0} van de 24 uur van gisteren binnen. Het totaal loopt nog op.`);
    }
    return lines.length ? `<div class="note">${lines.join(' ')}</div>` : '';
  }

  // 'Ontwikkeling' zoals in de Frank-app: verschil (werkelijk − verwacht) per dag of per maand.
  devHtml() {
    const md = this.e.account_month_difference;
    const yt = this.e.account_year_total;
    const mode = this.st.dev === 'year' && yt ? 'year' : 'month';
    let bars = [];
    let ticks = [];
    let note = '';
    if (mode === 'month') {
      const days = md?.attributes.days || [];
      const ref = days.length ? new Date(days[0].date) : new Date();
      const n = new Date(ref.getFullYear(), ref.getMonth() + 1, 0).getDate();
      const byDate = Object.fromEntries(days.map((d) => [d.date, d]));
      for (let i = 1; i <= n; i++) {
        const iso = `${ref.getFullYear()}-${String(ref.getMonth() + 1).padStart(2, '0')}-${String(i).padStart(2, '0')}`;
        const d = byDate[iso] || {};
        bars.push({ key: iso, v: d.difference ?? null, exp: d.expected, act: d.actual, label: new Date(iso).toLocaleDateString('nl-NL', { weekday: 'short', day: 'numeric', month: 'long' }) });
      }
      ticks = [7, 14, 21, 28].map((i) => [i - 1, String(i)]);
      if (days.length && days.some((d) => d.difference == null)) {
        note = 'Lege dagen: Frank geeft geen verwachting per dag. HAFrank onthoudt die vanaf de dag van installatie; vanaf volgende maand is de hele maand gevuld.';
      }
    } else {
      const a = yt.attributes;
      const byKey = Object.fromEntries((a.months || []).map((m) => [m.month, m]));
      const start = new Date(a.start);
      for (let i = 0; i < 12; i++) {
        const dt = new Date(start.getFullYear(), start.getMonth() + i, 1);
        const key = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`;
        const m = byKey[key] || {};
        bars.push({ key, v: m.difference ?? null, exp: m.expected, act: m.actual, current: m.current, label: dt.toLocaleDateString('nl-NL', { month: 'long', year: 'numeric' }) + (m.current ? ' (loopt nog)' : '') });
        ticks.push([i, dt.toLocaleDateString('nl-NL', { month: 'narrow' }).toUpperCase()]);
      }
    }
    const up = bars.reduce((t, b) => t + (b.v > 0 ? b.v : 0), 0);
    const down = bars.reduce((t, b) => t + (b.v < 0 ? -b.v : 0), 0);
    const mx = Math.max(5, Math.ceil(Math.max(...bars.map((b) => Math.abs(b.v || 0))) / 5) * 5);
    const W = 320, H = 150, top = 8, bottom = 128, mid = (top + bottom) / 2, lw = 28;
    const cw = (W - lw) / bars.length;
    const y = (v) => mid - (v / mx) * (mid - top);
    const rects = bars
      .map((b, i) => {
        const x = i * cw + cw * 0.18;
        const w = Math.max(2, cw * 0.64);
        const hit = `<rect data-sel="${b.key}" x="${i * cw}" y="${top}" width="${cw}" height="${bottom - top}" fill="transparent" style="cursor:pointer"></rect>`;
        if (b.v == null) return hit;
        const h = Math.max(1.5, Math.abs(y(b.v) - mid));
        const color = b.v > 0 ? 'var(--up)' : 'var(--cheap)';
        const sel = this.st.sel === b.key;
        return `<rect x="${x}" y="${b.v > 0 ? mid - h : mid}" width="${w}" height="${h}" rx="${Math.min(3, w / 3)}" fill="${color}" opacity="${b.current ? 0.55 : 1}" ${sel ? 'stroke="var(--primary-text-color)" stroke-width="1.5"' : ''}></rect>${hit}`;
      })
      .join('');
    const grid = [mx, 0, -mx]
      .map((v) => `<line x1="0" x2="${W - lw}" y1="${y(v)}" y2="${y(v)}" stroke="var(--divider-color)" stroke-width="1"></line><text x="${W - 2}" y="${y(v) + 4}" text-anchor="end">${v}</text>`)
      .join('');
    const xt = ticks.map(([i, t]) => `<text x="${i * cw + cw / 2}" y="${H - 6}" text-anchor="middle">${t}</text>`).join('');
    const picked = bars.find((b) => b.key === this.st.sel);
    const info = picked
      ? `<div class="kv pick"><span><b>${picked.label}</b></span><span></span>
          <span>Verwacht</span><span>${eur(picked.exp)}</span>
          <span>Werkelijk</span><span>${eur(picked.act)}</span>
          <span>Verschil</span><span>${picked.v == null ? 'niet bekend' : signed(picked.v)}</span></div>`
      : `<div class="note">Tik op een staaf voor verwacht, werkelijk en verschil.</div>`;
    return `<section>
      <h2>Ontwikkeling ${mode === 'month' ? 'deze maand' : 'dit contractjaar'}<small>volgens Frank</small></h2>
      <div class="kv dev">
        <span><span class="arrow" style="color:var(--up)">↑</span> Boven verwachting</span><span>${eur(up)}</span>
        <span><span class="arrow" style="color:var(--cheap)">↓</span> Onder verwachting</span><span>${eur(down)}</span>
      </div>
      <svg class="devchart" viewBox="0 0 ${W} ${H}">${grid}${rects}${xt}</svg>
      ${info}
      ${note ? `<div class="note">${note}</div>` : ''}
      <div class="tabs seg">
        <button data-k="dev" data-v="month" aria-pressed="${mode === 'month'}">Deze maand</button>
        <button data-k="dev" data-v="year" aria-pressed="${mode === 'year'}" ${yt ? '' : 'disabled'}>Dit jaar</button>
      </div>
    </section>`;
  }

  // Joulo: alleen de ERE's. Bedragen die nog niet vaststaan heten 'schatting'.
  ereHtml() {
    const v = (k) => this.val(k);
    const a = this.e.ere_year.attributes;
    const year = a.year || new Date().getFullYear();
    const n1 = (x) => (x == null ? '–' : num(x, 1));
    const byMonth = Object.fromEntries((a.months || []).map((m) => [m.month, m.ere]));
    const months = Array.from({ length: 12 }, (_, i) => {
      const key = `${year}-${String(i + 1).padStart(2, '0')}`;
      return [key, byMonth[key] ?? null];
    });
    const mx = Math.max(1, ...months.map(([, e]) => e || 0));
    const W = 320, H = 96, bh = 72, cw = W / 12;
    const nowKey = new Date().toISOString().slice(0, 7);
    const bars = months
      .map(([key, e], i) => {
        const h = e ? Math.max(1.5, (e / mx) * bh) : 0;
        const lbl = new Date(key + '-01').toLocaleDateString('nl-NL', { month: 'narrow' }).toUpperCase();
        return `${h ? `<rect x="${i * cw + cw * 0.18}" y="${bh - h}" width="${cw * 0.64}" height="${h}" rx="2" fill="var(--cheap)" opacity="${key === nowKey ? 0.55 : 1}"><title>${new Date(key + '-01').toLocaleDateString('nl-NL', { month: 'long' })}: ${n1(e)} ERE</title></rect>` : ''}<text x="${i * cw + cw / 2}" y="${H - 4}" text-anchor="middle">${lbl}</text>`;
      })
      .join('');
    const q = (a.quarters || [])
      .map((r) => `<span>${esc(String(r.quarter || '').replace('-', ' '))}</span><span>${n1(r.ere)}</span><span>${n1(r.sold_ere)}</span><span>${r.price_per_ere == null ? '–' : eur(r.price_per_ere, 3)}</span>`)
      .join('');
    return `<section>
      <h2>ERE's ${year}<small>Joulo</small></h2>
      <div class="tiles">
        <div><span>Uitbetaald</span><b>${eur(v('ere_paid'))}</b></div>
        <div><span>Nog te ontvangen</span><b>${eur(v('ere_to_receive'))}</b></div>
        <div><span>Prognose ${year} <span class="badge est">schatting</span></span><b>${eur(v('ere_forecast_year'))}</b></div>
      </div>
      <div class="kv">
        <span>ERE's dit jaar</span><span>${n1(v('ere_year'))}</span>
        <span>ERE's deze maand</span><span>${n1(v('ere_month'))}</span>
        <span>Nog niet verkocht</span><span>${n1(v('ere_unsold'))} ERE · ≈ ${eur(v('ere_unsold_value'))}</span>
      </div>
      <div class="sub" style="margin-top:12px">ERE's per maand</div>
      <svg class="devchart" viewBox="0 0 ${W} ${H}">${bars}</svg>
      ${q ? `<div class="sub" style="margin-top:8px">Per kwartaal</div><div class="qgrid"><span>Kwartaal</span><span>ERE's</span><span>Verkocht</span><span>Prijs/ERE</span>${q}</div>` : ''}
      <div class="note">Prijs nu ${eur(v('ere_price'), 3)} per ERE (Joulo) · servicekosten ${v('ere_fee') == null ? '–' : num(v('ere_fee'), 0) + '%'}. Joulo betaalt per kwartaal uit; de prognose en de waarde van nog niet verkochte ERE's hangen af van de ERE-prijs.</div>
    </section>`;
  }

  yearHtml() {
    if (!this.show('year')) return '';
    const s = this.e.account_year_total;
    if (!s) return '';
    const a = s.attributes;
    if (a.contract_start_unknown) {
      return `<section><h2>Dit contractjaar</h2><p class="note">Start van je contract onbekend. Vul hem in via de integratie → Configureren → Contractjaar.</p></section>`;
    }
    const d = (iso) => new Date(iso).toLocaleDateString('nl-NL', { day: 'numeric', month: 'short', year: 'numeric' });
    const endIncl = new Date(new Date(a.end).getTime() - 864e5);
    const label = (k) => new Date(k + '-01').toLocaleDateString('nl-NL', { month: 'short', year: '2-digit' });
    const tot = this.val('account_year_total');
    const back = tot <= 0;
    const fc = this.val('account_year_forecast');
    return `<section>
      <h2>Dit contractjaar<small>${d(a.start)} t/m ${d(endIncl)}</small></h2>
      <div class="saldo"><span class="big">${back ? '−' : '+'} ${eur(Math.abs(tot))}</span><span class="badge" style="background:${back ? 'var(--cheap)' : 'var(--dear)'}">${back ? 'Tot nu terug' : 'Tot nu bijbetalen'}</span></div>
      <div class="kv">
        <span>Al verrekend</span><span>${signed(a.settled)}</span>
        <span>Nog te verrekenen</span><span>${signed(a.pending)}</span>
        ${fc != null ? `<span>Incl. prognose deze maand</span><span>${signed(fc)}</span>` : ''}
        <span>Jaarafrekening</span><span>na ${d(endIncl)}</span>
      </div>
      ${a.missing_months && a.missing_months.length ? `<div class="note">Van ${a.missing_months.length} maand(en) heeft Frank geen cijfers (${a.missing_months.map(label).join(', ')}). Staan ze wel in de app, vul ze dan in via de integratie → Configureren → Contractjaar.</div>` : ''}
      <div class="note">Negatief = terugkrijgen. Frank verrekent elk maandverschil twee maanden later. De jaarafrekening kan nog afwijken, bijvoorbeeld door saldering van je zonnepanelen.</div>
    </section>`;
  }

  observe() {
    const svg = this.shadowRoot.querySelector('.chart svg');
    if (this._ro) this._ro.disconnect();
    if (svg) {
      this._ro = this._ro || new ResizeObserver(() => {
        this._chartSig = null;
        this.draw();
      });
      this._ro.observe(svg);
    }
  }

  draw() {
    const svg = this.shadowRoot.querySelector('.chart svg');
    const price = this.e && this.e.electricity_price;
    if (!svg || !price) return;
    const list = this.st.day === 'today' ? price.attributes.prices_today || [] : price.attributes.prices_tomorrow || [];
    const empty = this.shadowRoot.querySelector('.empty');
    svg.style.display = list.length ? 'block' : 'none';
    empty.hidden = !!list.length;
    if (!list.length) return;
    const W = svg.clientWidth || 300, H = 200, L = 40, B = 20, T = 6;
    const sig = [this.st.day, this.st.mode, W, list.length, list[0] && list[0][0], list.map((p) => p[1]).join(), Math.floor(Date.now() / 9e5)].join('|');
    if (sig === this._chartSig) return;
    this._chartSig = sig;
    const idx = this.st.mode === 'all' ? 1 : 2;
    const d = list.map((p) => p[idx]);
    const all = list.map((p) => p[1]);
    const sorted = [...all].sort((a, b) => a - b);
    const q1 = sorted[Math.floor(sorted.length / 4) - 1] ?? sorted[0];
    const q3 = sorted[sorted.length - Math.floor(sorted.length / 4)] ?? sorted[sorted.length - 1];
    const col = (v) => (v <= q1 ? 'var(--cheap)' : v >= q3 ? 'var(--dear)' : 'var(--mid)');
    const mx = Math.ceil(Math.max(...d) * 20) / 20;
    const mnRaw = Math.min(...d);
    const lo = mnRaw < 0 ? Math.floor(mnRaw * 20) / 20 : Math.max(0, Math.floor(mnRaw * 20) / 20 - 0.05);
    const rg = mx - lo || 0.05;
    const n = Math.max(1, Math.round(rg / 0.05));
    const y = (v) => T + (H - T - B) * (1 - (v - lo) / rg);
    const bw = (W - L) / d.length;
    const now = Date.now();
    const cur = this.st.day === 'today' ? list.findIndex((p, i) => new Date(p[0]) <= now && (!list[i + 1] || new Date(list[i + 1][0]) > now)) : -1;
    let s = '';
    for (let g = 0; g <= n; g++) {
      const v = lo + (rg * g) / n;
      s += `<line x1="${L}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="var(--divider-color)"/><text x="${L - 5}" y="${y(v) + 4}" text-anchor="end" font-size="10" fill="var(--secondary-text-color)">${v.toFixed(2).replace('.', ',')}</text>`;
    }
    d.forEach((v, i) => {
      const top = Math.min(y(v), y(Math.max(lo, 0)));
      const h = Math.max(Math.abs(y(Math.max(lo, 0)) - y(v)), 1);
      s += `<rect x="${L + i * bw + 0.5}" y="${top}" width="${Math.max(bw - 1, 1)}" height="${h}" rx="1" fill="${i === cur ? 'var(--pri)' : col(all[i])}" opacity="${cur >= 0 && i < cur ? 0.45 : 1}"/>`;
    });
    const step = W < 420 ? 6 : 3;
    const perHour = d.length / 24;
    for (let h = 0; h <= 24; h += step) {
      s += `<text x="${L + h * perHour * bw}" y="${H - 5}" text-anchor="${h === 0 ? 'start' : h === 24 ? 'end' : 'middle'}" font-size="10" fill="var(--secondary-text-color)">${String(h).padStart(2, '0')}:00</text>`;
    }
    svg.innerHTML = s;
    const tip = this.shadowRoot.querySelector('.tip');
    svg.onpointermove = (e) => {
      const r = svg.getBoundingClientRect();
      const i = Math.floor((e.clientX - r.left - L) / bw);
      if (i < 0 || i >= d.length) return (tip.style.display = 'none');
      tip.style.display = 'block';
      tip.style.left = e.clientX - r.left + 'px';
      tip.style.top = e.clientY - r.top + 'px';
      tip.textContent = `${hm(list[i][0])}  ${eur(d[i], 3)}${idx === 1 ? ' all-in' : ' kaal'}`;
    };
    svg.onpointerleave = () => (tip.style.display = 'none');
  }

  connectedCallback() {
    if (this._card) {
      this.observe();
      this._chartSig = null;
      this.draw();
    }
  }

  disconnectedCallback() {
    if (this._ro) this._ro.disconnect();
    this._ro = null;
  }
}

if (!customElements.get('hafrank-card')) {
  customElements.define('hafrank-card', HAFrankCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: 'hafrank-card', name: 'HAFrank', description: 'Frank Energie kwartierprijzen en saldo', preview: true });
}
