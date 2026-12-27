import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import "./style.css";

function toast(m, err) {
  const t = document.body.appendChild(document.createElement("div"));
  t.className = "toast" + (err ? " err" : ""); t.role = "status"; t.textContent = m; setTimeout(() => t.remove(), 3500);
}
async function api(url, body, method = body ? "POST" : "GET") {
  const r = await fetch(`/api/${url}`, { method, headers: { "Content-Type": "application/json", "X-CSRFToken": document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "" }, body: body && JSON.stringify(body) });
  const d = await r.json().catch(() => null);
  if (r.status === 403 && url !== "connexion/") location.reload();
  if (!r.ok || d === null) {
    toast(d ? d.erreur?.toString() || Object.values(d).flat().join(" ") : "Le serveur ne répond pas. Vérifiez que Django est lancé.", true);
    throw new Error("api");
  }
  return d;
}
addEventListener("unhandledrejection", e => e.reason?.message === "api" && e.preventDefault());
const retard = c => c.situation.startsWith("HORS");
const couleur = c => retard(c) || c.situation.startsWith("Dépassement") ? "rouge" : c.statut.startsWith("Bloqué") ? "orange" : "";
const Table = ({ t, l }) => <div className="table"><table><thead><tr>{t.map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{l.length ? l : <tr><td colSpan={t.length}>Aucun élément à afficher.</td></tr>}</tbody></table></div>;
const Choix = ({ l, k = "nom", ...p }) => <select {...p}><option value="">—</option>{l.map(x => <option key={x.id} value={x.id}>{x[k]}</option>)}</select>;

function stats(l) {
  const d = l.filter(c => c.delai !== null), t = l.filter(c => c.statut === "Traité" && c.delai !== null);
  return [l.length, l.filter(c => c.statut === "Traité").length, l.filter(c => c.statut !== "Traité").length,
    l.filter(c => c.statut.startsWith("Bloqué")).length, l.filter(c => retard(c) || c.situation.startsWith("Dépassement")).length,
    d.length ? Math.round(100 * (1 - d.filter(c => retard(c) || c.situation.startsWith("Dépassement")).length / d.length)) + " %" : "-",
    t.length ? (t.reduce((s, c) => s + c.delai, 0) / t.length).toFixed(1) + " h" +
      (t.some(c => c.delai_estime) ? " *" : "") : "-"];
}
const noms = ["Reçus", "Traités", "Non clôturés", "Bloqués", "Dépassements", "Respect des délais", "Délai moyen (h)"];
const icones = ["inbox", "check", "clock", "pause", "alert", "target", "calendar"];
const Icone = ({ nom, size = 18 }) => {
  const chemins = {
    inbox: <><path d="M4 4h16l2 11h-6l-2 3h-4l-2-3H2L4 4Z" /><path d="M2 15h6l2 3h4l2-3h6M8 9h8" /></>,
    check: <><path d="m5 12 4 4L19 6" /><circle cx="12" cy="12" r="9" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    pause: <><circle cx="12" cy="12" r="9" /><path d="M10 9v6m4-6v6" /></>,
    alert: <><path d="m12 3 10 18H2L12 3Z" /><path d="M12 9v4m0 3h.01" /></>,
    target: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></>,
    dashboard: <><rect x="3" y="3" width="8" height="8" rx="2" /><rect x="13" y="3" width="8" height="5" rx="2" /><rect x="13" y="10" width="8" height="11" rx="2" /><rect x="3" y="13" width="8" height="8" rx="2" /></>,
    download: <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /><path d="m7 10 5 5 5-5M12 15V3" /></>,
    edit: <><path d="M12 20h9" /><path d="m16.5 3.5 4 4L8 20l-5 1 1-5 12.5-12.5Z" /></>,
    layers: <><path d="m12 3 9 5-9 5-9-5 9-5Z" /><path d="m3 12 9 5 9-5M3 16l9 5 9-5" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 5 5" /></>,
    eye: <><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z" /><circle cx="12" cy="12" r="3" /></>,
    eyeOff: <><path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8" /><path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a15 15 0 0 1-3 3.8M6.2 6.2C3.5 8 2 12 2 12s3.6 7 10 7a10.8 10.8 0 0 0 4.1-.8" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9ZM10 21h4" /></>,
    logout: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5M21 12H9" /></>,
    settings: <><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.6a8 8 0 0 1-1.8 1l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.8-1l-1.7.6-1.4-2.4 1.4-1.1a8 8 0 0 1 0-2l-1.4-1.1 1.4-2.4 1.7.6a8 8 0 0 1 1.8-1l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.8 1l1.7-.6 1.4 2.4-1.4 1.1a8 8 0 0 1 0 2Z" /></>,
  };
  return <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{chemins[nom]}</svg>;
};

function Graphes({ courriers, departements }) {
  const parts = [["Traités à temps", "#1f8a5b", c => c.situation === "Traité dans les délais"], ["Traités en retard", "#d98e04", c => c.situation.startsWith("Dépassement")],
    ["En cours, à temps", "#2c549f", c => c.situation.startsWith("En cours")], ["Bloqués, à temps", "#8a6bb8", c => c.situation.startsWith("Bloqué")],
    ["Hors délai", "#c0392b", retard], ["Non transmis", "#9aa7b5", c => c.situation === "Non transmis"]].map(([n, k, f]) => [n, k, courriers.filter(f).length]);
  return <div className="graphes"><div className="carte"><h3>Situation des dossiers</h3>
    <div className="pile" aria-hidden="true">{parts.map(([n, k, v]) => <div key={n} style={{ flex: v, background: k }} />)}</div>
    {parts.map(([n, k, v]) => <div className="leg" key={n}><span><i style={{ background: k }} />{n}</span><b>{v}</b></div>)}</div>
    <div className="carte"><h3>Respect des délais par département</h3>{departements.map(d => { const t = stats(courriers.filter(c => c.departement === d.id))[5];
      return <div key={d.id}><div className="leg"><span>{d.code}</span><b>{t}</b></div><div className="barre"><div style={{ width: t === "-" ? 0 : parseInt(t) + "%" }} /></div></div>; })}</div></div>;
}

function Bord({ courriers, departements, cadres }) {
  const groupe = (titre, liste, cle, nom) => <><h3>{titre}</h3><Table t={[titre, ...noms]} l={liste
    .map(x => [x[nom], stats(courriers.filter(c => c[cle] === x.id))]).sort((a, b) => b[1][4] - a[1][4])
    .map(([n, s]) => <tr key={n}><td>{n}</td>{s.map((v, i) => <td key={i}>{v}</td>)}</tr>)} /></>;
  const departementsAvecCadres = departements.map(d => ({
    departement: d,
    cadres: cadres.filter(c => c.departement === d.id).map(c => c.nom).join(", ") || "Aucun cadre affecté",
    statistiques: stats(courriers.filter(c => c.departement === d.id)),
  })).sort((a, b) => b.statistiques[4] - a.statistiques[4]);
  return <><section className="welcome-card"><div><span className="eyebrow">VUE D’ENSEMBLE</span><h2>Bonjour, voici votre activité.</h2><p>Suivez l’avancement et les délais de traitement de votre courrier en un coup d’œil.</p></div><div className="welcome-mark"><Icone nom="layers" size={30} /></div></section>
    <div className="k">{stats(courriers).map((v, i) => <article className={`metric-card ${i === 4 ? "metric-alert" : ""}`} key={i}>
      <span className="metric-icon"><Icone nom={icones[i]} /></span><span className="metric-label">{noms[i]}</span><b>{v}</b>
    </article>)}</div>
    <Graphes courriers={courriers} departements={departements} />
    <h3>Départements et cadres responsables</h3><Table t={["Département", "Cadre(s) responsable(s)", ...noms]} l={departementsAvecCadres
      .map(({ departement, cadres: responsables, statistiques }) => <tr key={departement.id}><td>{departement.code}</td><td>{responsables}</td>
        {statistiques.map((v, i) => <td key={i}>{v}</td>)}</tr>)} />
    {groupe("Activité par cadre", cadres, "cadre", "nom")}</>;
}

function Saisie({ recharger }) {
  const jour = new Date().toLocaleDateString("fr-CA");
  return <form className="grille" onSubmit={async e => {
    e.preventDefault(); const f = e.target, d = Object.fromEntries(new FormData(f));
    d.heure_arrivee ||= null;
    const c = await api("courriers/", d); toast("Courrier enregistré : " + c.chrono); f.reset(); recharger();
  }}>
    <label>Date d’arrivée<input type="date" name="date_reception" defaultValue={jour} required /></label>
    <label>Heure<input type="time" name="heure_arrivee" /></label>
    <label>Expéditeur<input name="expediteur" required /></label>
    <label className="large">Objet<textarea name="objet" required /></label>
    <label className="large">Observations<textarea name="observations" /></label>
    <button>Enregistrer le courrier</button></form>;
}

function Cotation({ courriers, departements, cadres, parametres, recharger }) {
  const [dep, setDep] = useState(""), [sel, setSel] = useState({}), [ins, setIns] = useState(""), [date, setDate] = useState("");
  const [heure, setHeure] = useState(() => new Date().toTimeString().slice(0, 5));
  const ids = Object.keys(sel), max = parametres[0]?.taille_lot || 5;
  return <><div className="carte grille"><label>Département<Choix l={departements} k="code" value={dep} onChange={e => { setDep(e.target.value); setSel({}); }} /></label>
    <label>Date de cotation (vide = aujourd’hui)<input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
    <label>Heure de transmission<input type="time" value={heure} onChange={e => setHeure(e.target.value)} required /></label>
    <label>Instruction commune<input value={ins} onChange={e => setIns(e.target.value)} /></label></div><p><b>{ids.length} / {max}</b> dossiers sélectionnés</p>
    <Table t={["Choisir", "N° chrono", "Expéditeur", "Objet", "Cadre chargé"]} l={courriers.filter(c => !c.date_transmission).map(c =>
      <tr key={c.id}><td><input type="checkbox" checked={c.id in sel} disabled={!dep || (!(c.id in sel) && ids.length >= max)}
        onChange={() => setSel(s => { const n = { ...s }; c.id in n ? delete n[c.id] : n[c.id] = ""; return n; })} /></td>
        <td>{c.chrono}</td><td>{c.expediteur}</td><td>{c.objet}</td>
        <td>{c.id in sel && <Choix l={cadres.filter(k => k.departement == dep)} value={sel[c.id]} onChange={e => setSel({ ...sel, [c.id]: e.target.value })} />}</td></tr>)} />
    <p><button onClick={async () => {
      const r = await api("coter/", { departement: dep, date, heure_transmission: heure, instruction: ins, lignes: ids.map(id => ({ id: +id, cadre: sel[id] })) });
      toast("Lot coté : " + r.cotation); setSel({}); recharger();
    }}>Coter le lot</button></p></>;
}

function HeureCourrier({ courrier, champ, libelle, recharger }) {
  const [heure, setHeure] = useState(courrier[champ]?.slice(0, 5) || "");
  useEffect(() => setHeure(courrier[champ]?.slice(0, 5) || ""), [courrier.id, courrier[champ]]);
  return <input type="time" aria-label={`${libelle} ${courrier.chrono}`}
    value={heure} disabled={champ === "heure_finalisation" && !courrier.date_finalisation}
    onChange={e => setHeure(e.target.value)}
    onBlur={async () => {
      if (heure !== (courrier[champ]?.slice(0, 5) || "")) {
        await api(`courriers/${courrier.id}/`, { [champ]: heure || null }, "PATCH");
        recharger();
      }
    }} />;
}

function Suivi({ courriers, recharger }) {
  const [q, setQ] = useState(""), [statut, setStatut] = useState("");
  const visibles = courriers.filter(c => (!statut || c.statut === statut)
    && `${c.chrono} ${c.expediteur} ${c.objet} ${c.cadre_nom}`.toLowerCase().includes(q.toLowerCase()));
  return <><div className="suivi-filtres">
    <input type="search" aria-label="Rechercher" placeholder="Rechercher un numéro, un expéditeur, un objet…" value={q} onChange={e => setQ(e.target.value)} />
    <label>Filtrer par statut<select aria-label="Filtrer par statut" value={statut} onChange={e => setStatut(e.target.value)}>
      <option value="">Tous les statuts</option>{["En cours", "Traité", "Bloqué/En attente"].map(s => <option key={s}>{s}</option>)}
    </select></label><span>{visibles.length} courrier{visibles.length === 1 ? "" : "s"}</span>
  </div>
    <Table t={["N° chrono", "Réception", "Expéditeur", "Objet", "Dépt", "Cadre", "Transmission", "Heure", "Statut", "Finalisation", "Heure", "Délai (h)", "Situation"]}
      l={visibles.map(c =>
        <tr key={c.id} className={couleur(c)}><td className="nb">{c.chrono}</td><td className="nb">{c.date_reception}</td><td>{c.expediteur}</td><td>{c.objet}</td><td>{c.departement_code}</td><td>{c.cadre_nom}</td><td>{c.date_transmission}</td>
          <td><HeureCourrier courrier={c} champ="heure_transmission" libelle="Heure de transmission" recharger={recharger} /></td>
          <td><select value={c.statut} onChange={async e => { await api(`courriers/${c.id}/`, { statut: e.target.value }, "PATCH"); recharger(); }}>
            {["En cours", "Traité", "Bloqué/En attente"].map(s => <option key={s}>{s}</option>)}</select></td>
          <td>{c.date_finalisation}</td>
          <td><HeureCourrier courrier={c} champ="heure_finalisation" libelle="Heure de finalisation" recharger={recharger} /></td>
          <td>{c.delai === null ? "—" : `${Number(c.delai).toFixed(1)} h${c.delai_estime ? " *" : ""}`}</td>
          <td><span className="badge">{c.situation}</span></td></tr>)} /></>;
}

function Relances({ courriers, relances, recharger }) {
  return <><h3>Dossiers à relancer</h3><Table t={["N° chrono", "Cadre", "E-mail", "Objet", "Délai (h)", "Action"]} l={courriers.filter(retard).map(c =>
    <tr key={c.id} className="rouge"><td className="nb">{c.chrono}</td><td>{c.cadre_nom || "Aucun cadre affecté"}</td>
      <td>{c.cadre_email || "E-mail manquant"}</td><td>{c.objet}</td><td>{c.delai}</td><td><button disabled={!c.cadre_email} onClick={async () => {
        await api("relances/", { courrier: c.id });
        toast(`E-mail de relance envoyé à ${c.cadre_email}`);
        recharger();
      }}>Envoyer l’e-mail</button></td></tr>)} />
    <h3>Journal des relances</h3><Table t={["Date", "N° chrono", "Cadre", "Niveau", "Canal"]} l={relances.map(r =>
      <tr key={r.id}><td>{new Date(r.date).toLocaleString("fr")}</td><td>{r.chrono}</td><td>{r.cadre}</td><td>{r.niveau}</td><td>{r.canal}</td></tr>)} /></>;
}

function Parametres({ parametres, departements, cadres, recharger }) {
  const envoi = (url, method) => async e => { e.preventDefault(); const d = Object.fromEntries(new FormData(e.target));
    const f = e.target; await api(url, d, method); toast("Enregistré"); if (method === "POST") f.reset(); recharger(); };
  const p = parametres[0];
  return <>{p && <form className="grille" onSubmit={envoi(`parametres/${p.id}/`, "PUT")}>
    <label>Délai (heures)<input name="delai" type="number" min="1" defaultValue={p.delai} /></label>
    <label>Préfixe<input name="prefixe" defaultValue={p.prefixe} /></label>
    <label>Taille du lot<input name="taille_lot" type="number" min="1" defaultValue={p.taille_lot} /></label><button className="large">Enregistrer les règles</button></form>}
    <h3>Ajouter un département</h3><form onSubmit={envoi("departements/", "POST")}><input name="code" placeholder="Code" required /> <input name="libelle" placeholder="Libellé" /> <button>Ajouter</button></form>
    <h3>Ajouter un cadre</h3><form onSubmit={envoi("cadres/", "POST")}><input name="nom" placeholder="Nom" required /> <Choix name="departement" l={departements} k="code" required /> <input name="email" type="email" placeholder="E-mail" /> <button>Ajouter</button></form>
  </>;
}

const pages = { "Tableau de bord": Bord, "Saisie": Saisie, "Cotation par lot": Cotation, "Suivi courrier": Suivi, "Relances": Relances, "Paramètres": Parametres };
const pageIcones = { "Tableau de bord": "dashboard", "Saisie": "edit", "Cotation par lot": "layers", "Suivi courrier": "search", "Relances": "bell", "Paramètres": "settings" };
const descriptions = {
  "Tableau de bord": "Indicateurs actualisés toutes les 30 secondes. Les délais historiques sans heure sont estimés (*).",
  "Saisie": "Enregistrez les nouveaux courriers entrants en quelques instants.",
  "Cotation par lot": "Affectez les courriers aux cadres et transmettez les instructions.",
  "Suivi courrier": "Retrouvez et mettez à jour l’ensemble des dossiers.",
  "Relances": "Identifiez les retards et gardez une trace de vos relances.",
  "Paramètres": "Configurez les délais et gérez les équipes de votre service.",
};
function Connexion({ entrer }) {
  const [motDePasseVisible, setMotDePasseVisible] = useState(false);
  return <div className="login"><form onSubmit={async e => { e.preventDefault(); entrer(await api("connexion/", Object.fromEntries(new FormData(e.target)))); }}>
    <img src="/logo.png" alt="Logo CDEC" /><h2>Suivi du courrier</h2>
    <label>Identifiant<input name="username" autoComplete="username" required autoFocus /></label>
    <label>Mot de passe<div className="login-password">
      <input name="password" type={motDePasseVisible ? "text" : "password"} autoComplete="current-password" required />
      <button className="login-password-toggle" type="button" aria-label={motDePasseVisible ? "Masquer le mot de passe" : "Afficher le mot de passe"}
        aria-pressed={motDePasseVisible} onClick={() => setMotDePasseVisible(visible => !visible)}>
        <Icone nom={motDePasseVisible ? "eyeOff" : "eye"} />
      </button>
    </div></label>
    <button>Se connecter</button></form></div>;
}
function Racine() {
  const [u, setU] = useState();
  useEffect(() => { api("moi/").then(setU); }, []);
  if (!u) return null;
  return u.nom ? <App nom={u.nom} dg={u.dg} /> : <Connexion entrer={setU} />;
}
function App({ nom, dg }) {
  const [page, setPage] = useState("Tableau de bord"), [data, setData] = useState(null);
  const recharger = async () => {
    const k = ["courriers", "departements", "cadres", ...(dg ? [] : ["relances", "parametres"])];
    let v = await Promise.all(k.map(x => api(x + "/")));
    if (!dg && !v[4].length) v[4] = [await api("parametres/", {})];
    setData(Object.fromEntries(k.map((x, i) => [x, v[i]])));
  };
  useEffect(() => { recharger(); }, []);
  useEffect(() => {
    if (page !== "Tableau de bord") return;
    const actualiser = () => {
      if (document.visibilityState === "visible") recharger();
    };
    const interval = setInterval(actualiser, 30000);
    document.addEventListener("visibilitychange", actualiser);
    return () => {
      clearInterval(interval);
      document.removeEventListener("visibilitychange", actualiser);
    };
  }, [page]);
  const Page = pages[page];
  const liens = Object.keys(pages).slice(0, dg ? 1 : undefined);
  return <div className="app-shell"><nav className="sidebar">
    <div className="brand"><img src="/logo.png" alt="Logo CDEC" onError={e => e.target.remove()} /><div><strong>Suivi<span>Courrier</span></strong><small>ESPACE DE GESTION</small></div></div>
    <div className="nav-caption">MENU PRINCIPAL</div>
    <div className="nav-links">{liens.map(n => <button key={n} className={n === page ? "on" : ""} aria-current={n === page ? "page" : undefined} onClick={() => setPage(n)}><Icone nom={pageIcones[n]} /><span>{n}</span>{n === page && <i />}</button>)}</div>
    <div className="sidebar-bottom"><div className="service-chip"><span className="service-dot" />Service opérationnel</div>
      <div className="profile"><div className="avatar">{nom?.trim()?.charAt(0)?.toUpperCase() || "U"}</div><div className="profile-copy"><strong>{nom}</strong><small>{dg ? "Direction générale" : "Administrateur"}</small></div>
        <button className="logout" title="Se déconnecter" aria-label="Se déconnecter" onClick={async () => { await api("deconnexion/", {}); location.reload(); }}><Icone nom="logout" size={17} /></button></div>
    </div>
  </nav>
    <main className="main-area"><header className="topbar"><div><span className="breadcrumb">CDEC <b>/</b> Courrier</span><h1>{page}</h1><p>{descriptions[page]}</p></div>
      <div className="topbar-right">{page === "Tableau de bord" && <div className="export-actions">
        <a className="export-button" href="/api/tableau-de-bord/export/"><Icone nom="download" size={16} />Exporter Excel</a>
        <a className="export-button pdf" href="/api/tableau-de-bord/export/pdf/"><Icone nom="download" size={16} />Exporter PDF</a>
      </div>}
        <span className="today"><Icone nom="calendar" size={16} />{new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</span>
        <div className="top-avatar" title={nom}>{nom?.trim()?.charAt(0)?.toUpperCase() || "U"}</div></div>
    </header>
      <section className="page-content">{data ? <Page {...data} recharger={recharger} /> : <div className="loading-card"><span className="loader" />Chargement de votre espace…</div>}</section>
      <footer className="app-footer"><span>© {new Date().getFullYear()} CDEC · Direction des Affaires Générales</span><span><i className="service-dot" />Données synchronisées</span></footer>
    </main>
  </div>;
}
createRoot(document.getElementById("root")).render(<Racine />);
