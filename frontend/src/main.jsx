import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route, Navigate, NavLink, useNavigate, useParams } from "react-router-dom";
import axios from "axios";
import {
  LayoutDashboard, Users, BriefcaseBusiness, Building2, FileText,
  ReceiptText, LifeBuoy, Settings, Search, Plus, Bell, LogOut,
  CheckCircle2, Clock3, AlertTriangle, BarChart3, ArrowRight
} from "lucide-react";
import "./styles.css";

const api = axios.create({ baseURL: "/api/v1", withCredentials: true });
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("crm_access");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
let refreshPromise = null;
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config;
    const isAuthRequest = request?.url?.includes("/auth/login")
      || request?.url?.includes("/auth/refresh");
    if (error.response?.status !== 401 || !request || request._retry || isAuthRequest) {
      return Promise.reject(error);
    }

    request._retry = true;
    try {
      if (!refreshPromise) {
        refreshPromise = api.post("/auth/refresh")
          .then(({ data }) => {
            localStorage.setItem("crm_access", data.access_token);
            return data.access_token;
          })
          .finally(() => { refreshPromise = null; });
      }
      const accessToken = await refreshPromise;
      request.headers.Authorization = `Bearer ${accessToken}`;
      return api(request);
    } catch (refreshError) {
      localStorage.removeItem("crm_access");
      window.location.assign("/login");
      return Promise.reject(refreshError);
    }
  },
);

function getApiErrorMessage(error, fallback) {
  const detail = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail?.message) return detail.message;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join(" ");
  if (error.response?.status === 401) return "Please log in again.";
  return fallback;
}

function Login() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  async function submit(e) {
    e.preventBeforeDefault?.();
  }
  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    try {
      const { data } = await api.post("/auth/login", form);
      localStorage.setItem("crm_access", data.access_token);
      navigate("/app/today");
    } catch (err) {
      setError(getApiErrorMessage(err, "Could not sign in. Please check your details."));
    }
  }
  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="brand-mark">CL</div>
        <h1>Sign in</h1>
        <p>Access your client lifecycle workspace.</p>
        <form onSubmit={handleSubmit}>
          <label>Email<input type="email" value={form.email} onChange={(e) => setForm({...form, email: e.target.value})} required /></label>
          <label>Password<input type="password" value={form.password} onChange={(e) => setForm({...form, password: e.target.value})} required /></label>
          {error && <div className="error-box">{error}</div>}
          <button className="primary" type="submit">Sign in</button>
        </form>
      </section>
    </main>
  );
}

const nav = [
  { to: "/app/today", label: "My Day", icon: LayoutDashboard },
  { to: "/app/leads", label: "Leads", icon: Users },
  { to: "/app/deals", label: "Deals", icon: BriefcaseBusiness },
  { to: "/app/clients", label: "Clients", icon: Building2 },
  { to: "/app/quotations", label: "Documents", icon: FileText },
  { to: "/app/invoices", label: "Invoices", icon: ReceiptText },
  { to: "/app/tickets", label: "Support", icon: LifeBuoy },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

function Shell() {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [results, setResults] = useState([]);
  useEffect(() => {
    if (search.length < 2) { setResults([]); return; }
    const timer = setTimeout(async () => {
      try { const { data } = await api.get("/search", { params: { q: search } }); setResults(data.items); }
      catch { setResults([]); }
    }, 250);
    return () => clearTimeout(timer);
  }, [search]);
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand"><div className="brand-mark">CL</div><strong>Lifecycle</strong></div>
        <nav>{nav.map(({to,label,icon:Icon}) => (
          <NavLink key={to} to={to} className={({isActive}) => isActive ? "nav-link active" : "nav-link"}>
            <Icon size={18}/><span>{label}</span>
          </NavLink>
        ))}</nav>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="search-wrap">
            <Search size={17}/>
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search records"/>
            {results.length > 0 && <div className="search-results">{results.map(r => <button key={r.id} onClick={() => navigate(r.route)}><b>{r.title}</b><span>{r.type}</span></button>)}</div>}
          </div>
          <button className="quick-create" onClick={() => navigate("/app/leads")}><Plus size={17}/> Quick create</button>
          <button className="icon-button" aria-label="Notifications"><Bell size={18}/></button>
          <button className="icon-button" aria-label="Log out" onClick={async () => {
            try { await api.post("/auth/logout"); } catch { /* Local access token is still cleared below. */ }
            localStorage.removeItem("crm_access");
            navigate("/login");
          }}><LogOut size={18}/></button>
        </header>
        <main className="page"><Routes>
          <Route path="today" element={<MyDay/>}/>
          <Route path="leads" element={<Leads/>}/>
          <Route path="deals" element={<Deals/>}/>
          <Route path="clients" element={<Clients/>}/>
          <Route path="quotations" element={<Quotations/>}/>
          <Route path="invoices" element={<Invoices/>}/>
          <Route path="tickets" element={<Tickets/>}/>
          <Route path="settings" element={<SettingsPage/>}/>
          <Route path="*" element={<Navigate to="today"/>}/>
        </Routes></main>
      </div>
    </div>
  );
}

function PageHeader({title, action, onAction}) {
  return <div className="page-header"><div><p className="eyebrow">Working desk</p><h1>{title}</h1></div>{action && <button className="primary" onClick={onAction}><Plus size={16}/>{action}</button>}</div>
}

function DataTable({columns, rows, empty="No records yet."}) {
  if (!rows?.length) return <div className="empty-state"><p>{empty}</p></div>;
  return <div className="table-wrap"><table><thead><tr>{columns.map(c => <th key={c.key}>{c.label}</th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.id}>{columns.map(c => <td key={c.key}>{c.render ? c.render(row) : row[c.key] ?? "—"}</td>)}</tr>)}</tbody></table></div>
}

function useList(path) {
  const [data,setData] = useState({items: [], loading:true, error:""});
  useEffect(() => {
    api.get(path).then(r => setData({items:r.data.items || [], loading:false, error:""})).catch(e => setData({items:[],loading:false,error:e.response?.data?.detail?.message || "Something went wrong."}));
  }, [path]);
  return data;
}

function MyDay() {
  const data = useList("/my-day");
  const openItems = data.items || [];
  const completedItems = data.completed || [];
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const endOfToday = new Date(startOfToday);
  endOfToday.setDate(endOfToday.getDate() + 1);

  const overdue = openItems.filter(item => new Date(item.due_at) < startOfToday).length;
  const dueToday = openItems.filter(item => {
    const dueAt = new Date(item.due_at);
    return dueAt >= startOfToday && dueAt < endOfToday;
  }).length;
  const upcoming = openItems.length - overdue - dueToday;
  const totalTracked = openItems.length + completedItems.length;
  const completionRate = totalTracked ? Math.round((completedItems.length / totalTracked) * 100) : 0;

  const typeCounts = openItems.reduce((counts, item) => {
    const type = item.type || "Other";
    counts[type] = (counts[type] || 0) + 1;
    return counts;
  }, {});
  const typeRows = Object.entries(typeCounts).sort((a, b) => b[1] - a[1]);
  const maxTypeCount = Math.max(1, ...typeRows.map(([, count]) => count));

  async function completeFollowUp(item) {
    const outcome = window.prompt("Enter the outcome:");
    if (!outcome) return;
    try {
      await api.post(`/follow-ups/${item.id}/done`, { outcome });
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not complete follow-up.");
    }
  }
  async function snoozeFollowUp(item) {
    const due_at = window.prompt("Snooze until (YYYY-MM-DD HH:mm):");
    if (!due_at) return;
    try {
      await api.post(`/follow-ups/${item.id}/snooze`, { due_at: due_at.replace(" ", "T") });
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not snooze follow-up.");
    }
  }
  return <>
    <PageHeader title="My Day"/>
    {data.loading ? <div className="loading">Loading your work queue...</div> : data.error ? <div className="error-box">{data.error}</div> :
      <>
        <section className="my-day-overview">
          <article className="my-day-progress">
            <div>
              <p className="eyebrow">Daily progress</p>
              <h2>{completionRate}% complete</h2>
              <span>{completedItems.length} completed · {openItems.length} open</span>
            </div>
            <div
              className="progress-ring"
              style={{ "--progress": `${completionRate * 3.6}deg` }}
              aria-label={`${completionRate}% complete`}
            >
              <span>{completionRate}%</span>
            </div>
          </article>

          <article className="my-day-chart">
            <div className="chart-heading">
              <h2><BarChart3 size={17}/> Open follow-ups by type</h2>
              <span>{openItems.length} total</span>
            </div>
            {typeRows.length ? (
              <div className="bar-chart">
                {typeRows.map(([type, count]) => (
                  <div className="bar-row" key={type}>
                    <span className="bar-label">{type}</span>
                    <div className="bar-track">
                      <div className="bar-fill" style={{ width: `${(count / maxTypeCount) * 100}%` }} />
                    </div>
                    <b>{count}</b>
                  </div>
                ))}
              </div>
            ) : (
              <p className="chart-empty">No open follow-ups</p>
            )}
          </article>
        </section>

        <section className="my-day-flow" aria-label="Follow-up workflow">
          <div className="flow-step">
            <span className="flow-icon is-neutral"><Clock3 size={17}/></span>
            <div><b>Open</b><span>{openItems.length} follow-ups</span></div>
          </div>
          <ArrowRight className="flow-arrow" size={18}/>
          <div className="flow-step">
            <span className="flow-icon is-danger"><AlertTriangle size={17}/></span>
            <div><b>Overdue</b><span>{overdue} need attention</span></div>
          </div>
          <ArrowRight className="flow-arrow" size={18}/>
          <div className="flow-step">
            <span className="flow-icon is-amber"><Clock3 size={17}/></span>
            <div><b>Today</b><span>{dueToday} due today</span></div>
          </div>
          <ArrowRight className="flow-arrow" size={18}/>
          <div className="flow-step">
            <span className="flow-icon is-success"><CheckCircle2 size={17}/></span>
            <div><b>Upcoming</b><span>{upcoming} scheduled</span></div>
          </div>
        </section>

        <section className="work-queue">
          <h2><Clock3 size={18}/> Follow-ups</h2>
          {data.items.length ? data.items.map(item => <article className="queue-row" key={item.id}><div><b>{item.subject}</b><span>{item.type} · {new Date(item.due_at).toLocaleString()}</span></div><div className="queue-actions"><button onClick={() => snoozeFollowUp(item)}>Snooze</button><button onClick={() => completeFollowUp(item)}>Done</button></div></article>) : <div className="empty-state"><CheckCircle2/><p>Your work queue is clear.</p></div>}
        </section>
        <section className="work-queue completed-queue">
          <h2><CheckCircle2 size={18}/> Completed follow-ups</h2>
          {data.completed?.length ? data.completed.map(item => (
            <article className="completed-row" key={item.id}>
              <div>
                <b>{item.subject}</b>
                <span>{item.type} · Completed {new Date(item.updated_at).toLocaleString()}</span>
                <p>{item.outcome}</p>
              </div>
              <span className="completed-badge">Done</span>
            </article>
          )) : <p className="completed-empty">Completed follow-ups and their notes will appear here.</p>}
        </section>
      </>}
  </>
}

function Leads() {
  const data = useList("/leads");
  const [open,setOpen] = useState(false);
  const [formError,setFormError] = useState("");
  const [fieldErrors,setFieldErrors] = useState({});
  const [saving,setSaving] = useState(false);
  async function createLead(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const email = String(fd.get("email") || "").trim();
    const phone = String(fd.get("phone") || "").trim();
    setFormError("");
    setFieldErrors({});
    if (!email && !phone) {
      setFieldErrors({email: "Enter an email address or phone number.", phone: "Enter an email address or phone number."});
      return;
    }
    setSaving(true);
    try {
      await api.post("/leads", {
        name: String(fd.get("name") || "").trim(),
        org_name: String(fd.get("org_name") || "").trim() || null,
        email: email || null,
        phone: phone || null,
        source: fd.get("source"),
        requirement: String(fd.get("requirement") || "").trim(),
      });
      window.location.reload();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setFormError(getApiErrorMessage(err, "Could not save this lead. Please check the fields and try again."));
      setFieldErrors(detail?.fields || {});
      setSaving(false);
    }
  }
  return <>
    <PageHeader title="Leads" action="Add lead" onAction={() => setOpen(true)}/>
    {open && <form className="inline-form lead-form" onSubmit={createLead}>
      <label>Contact name<input name="name" placeholder="Contact name" minLength="2" maxLength="150" required/>{fieldErrors.name && <small className="field-error">{fieldErrors.name}</small>}</label>
      <label>Company<input name="org_name" placeholder="Company"/></label>
      <label>Email<input name="email" type="email" placeholder="name@company.com"/>{fieldErrors.email && <small className="field-error">{fieldErrors.email}</small>}</label>
      <label>Phone<input name="phone" type="tel" placeholder="+91 98765 43210"/>{fieldErrors.phone && <small className="field-error">{fieldErrors.phone}</small>}</label>
      <label>Source<select name="source"><option>Web</option><option>Referral</option><option>Event</option><option>Cold outreach</option><option>Partner</option><option>Other</option></select></label>
      <label className="lead-requirement">Requirement<textarea name="requirement" placeholder="What does the lead need?" maxLength="5000" required/>{fieldErrors.requirement && <small className="field-error">{fieldErrors.requirement}</small>}</label>
      <p className="form-hint">Provide at least one contact method: email or phone.</p>
      {formError && <p className="form-error">{formError}</p>}
      <div><button type="button" onClick={() => {setOpen(false);setFormError("");setFieldErrors({});}}>Cancel</button><button className="primary" type="submit" disabled={saving}>{saving ? "Saving..." : "Save lead"}</button></div>
    </form>}
    {data.loading ? <div className="loading">Loading leads...</div> : <DataTable empty="No leads have been added." rows={data.items} columns={[
      {key:"number",label:"ID"}, {key:"name",label:"Lead"}, {key:"org_name",label:"Company"},
      {key:"status",label:"Status",render:r => <span className={`status ${r.status.toLowerCase()}`}>{r.status}</span>}
    ]}/>}
  </>
}

function Deals() {
  const [showArchived, setShowArchived] = useState(false);
  const data = useList(showArchived ? "/deals?include_archived=true" : "/deals");
  const clients = useList("/clients");
  const stages = ["Discovery","Proposal","Negotiation","Won","Lost"];
  const progression = ["Discovery","Proposal","Negotiation"];
  const [open,setOpen] = useState(false);
  const [archiveCandidate, setArchiveCandidate] = useState(null);
  const [archivingDealId, setArchivingDealId] = useState(null);
  const [dealActionError, setDealActionError] = useState("");
  async function moveStage(deal, stage) {
    let reason = "";
    if (stage === "Lost") {
      reason = window.prompt("Enter the reason for losing this deal:");
      if (!reason) return;
    }
    try {
      await api.post(`/deals/${deal.id}/stage`, {stage, reason, version: deal.version});
      window.location.reload();
    } catch (err) {
      alert(getApiErrorMessage(err, "Could not move deal."));
    }
  }
  async function confirmArchiveDeal(deal) {
    setDealActionError("");
    setArchivingDealId(deal.id);
    try {
      await api.post(`/deals/${deal.id}/archive`, {version: deal.version});
      setArchiveCandidate(null);
      window.location.reload();
    } catch (err) {
      setDealActionError(getApiErrorMessage(err, "Could not archive this deal."));
      setArchivingDealId(null);
    }
  }
  async function restoreDeal(deal) {
    setDealActionError("");
    try {
      await api.post(`/deals/${deal.id}/restore`, {version: deal.version});
      setShowArchived(false);
      setArchiveCandidate(null);
      window.location.reload();
    } catch (err) {
      setDealActionError(getApiErrorMessage(err, "Could not restore this deal."));
    }
  }
  async function createDeal(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      await api.post("/deals", {
        client_id: fd.get("client_id"),
        title: fd.get("title"),
        value: Number(fd.get("value")),
        currency: fd.get("currency"),
        expected_close: new Date(`${fd.get("expected_close")}T12:00:00`).toISOString(),
      });
      setOpen(false);
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not create deal.");
    }
  }
  return (
    <>
      <PageHeader title="Deals" action="Add deal" onAction={() => setOpen(true)} />
      {open && (
        <form className="inline-form" onSubmit={createDeal}>
          <select name="client_id" required>
            <option value="">Choose client</option>
            {clients.items.map((client) => (
              <option key={client.id} value={client.id}>{client.name}</option>
            ))}
          </select>
          <input name="title" placeholder="Deal title" required />
          <input name="value" type="number" min="0.01" step="0.01" placeholder="Deal value" required />
          <select name="currency">
            <option>INR</option><option>USD</option><option>EUR</option><option>GBP</option><option>AED</option>
          </select>
          <input name="expected_close" type="date" required />
          <div>
            <button type="button" onClick={() => setOpen(false)}>Cancel</button>
            <button className="primary">Save deal</button>
          </div>
        </form>
      )}
      <div className="board-toolbar">
        <p>{showArchived ? "Archived deals are hidden from the active pipeline." : "Choose a deal action from its current-stage card."}</p>
        <button type="button" className="secondary-button" onClick={() => setShowArchived(!showArchived)}>
          {showArchived ? "Show active deals" : "Show archived"}
        </button>
      </div>
      {dealActionError && <p className="board-action-error" role="alert">{dealActionError}</p>}
      <div className="board-scroll">
        <div className="board">
          {stages.map((stage) => {
            const columnIndex = progression.indexOf(stage);
            const dealsInColumn = data.items.filter((deal) => {
              if (deal.stage === stage) return true;
              const currentIndex = progression.indexOf(deal.stage);
              if (currentIndex >= 0 && columnIndex >= 0) return columnIndex < currentIndex;
              return (deal.stage === "Won" || deal.stage === "Lost") && columnIndex >= 0;
            });
            const stageCount = data.items.filter((deal) => deal.stage === stage).length;

            return (
              <section className="board-column" key={stage}>
                <header className="board-column-header">
                  <div>
                    <h2>{stage}</h2>
                    <small>{stageCount} current · {dealsInColumn.length - stageCount} earlier</small>
                  </div>
                  <span aria-label={`${dealsInColumn.length} deals shown`}>{dealsInColumn.length}</span>
                </header>
                <div className="board-column-content">
                  {dealsInColumn.length === 0 ? (
                    <p className="board-empty">No deals in this stage.</p>
                  ) : dealsInColumn.map((deal) => {
                    const isCurrent = deal.stage === stage;
                    const client = clients.items.find((item) => item.id === deal.client_id);

                    if (!isCurrent) {
                      return (
                        <article className="deal-history-card" key={`${deal.id}-${stage}`}>
                          <div className="deal-history-heading">
                            <b>{deal.title}</b>
                            <span>Earlier</span>
                          </div>
                          {client && <span className="deal-client">{client.name}</span>}
                          <span className="deal-history-current">Now in {deal.stage}</span>
                        </article>
                      );
                    }

                    return (
                      <article className={`deal-card ${deal.archived_at ? "archived-deal-card" : ""}`} key={`${deal.id}-${stage}`}>
                        <div className="deal-card-heading">
                          <b>{deal.title}</b>
                          <span className={`deal-stage-badge ${deal.archived_at ? "is-archived" : "is-current"}`}>
                            {deal.archived_at ? "Archived" : "Current"}
                          </span>
                        </div>
                        {client && <span className="deal-client">{client.name}</span>}
                        <strong className="deal-value">
                          {deal.currency} {Number(deal.value).toLocaleString()}
                        </strong>
                        {!deal.archived_at && deal.stage !== "Won" && deal.stage !== "Lost" && (
                          <label className="stage-control">
                            <span>Move to</span>
                            <select
                              className="stage-select"
                              value={deal.stage}
                              aria-label={`Move ${deal.title}`}
                              onChange={(event) => moveStage(deal, event.target.value)}
                            >
                              {stages.map((option) => <option key={option} value={option}>{option}</option>)}
                            </select>
                          </label>
                        )}
                        {deal.stage === "Lost" && deal.lost_reason && (
                          <small className="lost-reason">Reason: {deal.lost_reason}</small>
                        )}
                        {deal.archived_at ? (
                          <button type="button" className="restore-deal" onClick={() => restoreDeal(deal)}>Restore deal</button>
                        ) : archiveCandidate === deal.id ? (
                          <div className="archive-confirm">
                            <span>Archive this deal? A Company Admin can restore it later.</span>
                            <div>
                              <button type="button" className="cancel-archive" onClick={() => setArchiveCandidate(null)}>Cancel</button>
                              <button type="button" className="confirm-archive" onClick={() => confirmArchiveDeal(deal)} disabled={archivingDealId === deal.id}>
                                {archivingDealId === deal.id ? "Archiving..." : "Confirm archive"}
                              </button>
                            </div>
                          </div>
                        ) : (
                          <button type="button" className="archive-deal" onClick={() => {setDealActionError("");setArchiveCandidate(deal.id);}}>Archive deal</button>
                        )}
                      </article>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      </div>
    </>
  );
}

function Clients() {
  const data = useList("/clients");
  const [open,setOpen] = useState(false);
  async function createClient(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      await api.post("/clients", {
        name: fd.get("name"),
        industry: fd.get("industry"),
        website: fd.get("website"),
        billing_address: fd.get("billing_address"),
        city: fd.get("city"),
        state: fd.get("state"),
        country: fd.get("country"),
        currency: fd.get("currency"),
      });
      setOpen(false);
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not create client.");
    }
  }
  return <><PageHeader title="Clients" action="Add client" onAction={() => setOpen(true)}/>
    {open && <form className="inline-form" onSubmit={createClient}>
      <input name="name" placeholder="Client name" required/>
      <input name="industry" placeholder="Industry"/>
      <input name="website" placeholder="Website"/>
      <input name="billing_address" placeholder="Billing address"/>
      <input name="city" placeholder="City"/>
      <input name="state" placeholder="State"/>
      <input name="country" placeholder="Country"/>
      <select name="currency"><option>INR</option><option>USD</option><option>EUR</option><option>GBP</option><option>AED</option></select>
      <div><button type="button" onClick={() => setOpen(false)}>Cancel</button><button className="primary">Save client</button></div>
    </form>}
    {data.loading ? <div className="loading">Loading clients...</div> : <DataTable empty="No clients have been added." rows={data.items} columns={[
    {key:"number",label:"Client ID"}, {key:"name",label:"Client"}, {key:"status",label:"Status"}, {key:"currency",label:"Billing currency"}
  ]}/>}</>
}

function Quotations() {
  const data = useList("/quotations");
  const clients = useList("/clients");
  const deals = useList("/deals");
  const [open,setOpen] = useState(false);
  async function createQuotation(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      await api.post("/quotations", {
        deal_id: fd.get("deal_id") || null,
        client_id: fd.get("client_id"),
        title: fd.get("title"),
        doc_date: new Date().toISOString(),
        valid_until: new Date(`${fd.get("valid_until")}T12:00:00`).toISOString(),
        currency: fd.get("currency"),
        overall_discount_pct: Number(fd.get("discount") || 0),
        terms: fd.get("terms"),
        items: [{
          name: fd.get("item"),
          description: fd.get("description"),
          quantity: Number(fd.get("quantity")),
          unit_price: Number(fd.get("unit_price")),
          discount_pct: 0,
          tax_pct: Number(fd.get("tax_pct")),
        }],
      });
      setOpen(false);
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not create quotation.");
    }
  }
  return <><PageHeader title="Proposals & Quotations" action="Add quotation" onAction={() => setOpen(true)}/>
    {open && <form className="inline-form" onSubmit={createQuotation}>
      <select name="client_id" required><option value="">Choose client</option>{clients.items.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
      <select name="deal_id"><option value="">Optional deal</option>{deals.items.map(d => <option key={d.id} value={d.id}>{d.title}</option>)}</select>
      <input name="title" placeholder="Quotation title" required/>
      <input name="item" placeholder="Item name" required/>
      <input name="description" placeholder="Description"/>
      <input name="quantity" type="number" min="0.001" step="0.001" value="1"/>
      <input name="unit_price" type="number" min="0.01" step="0.01" placeholder="Unit price" required/>
      <input name="tax_pct" type="number" min="0" max="100" step="0.01" value="18"/>
      <input name="discount" type="number" min="0" max="100" step="0.01" value="0"/>
      <select name="currency"><option>INR</option><option>USD</option><option>EUR</option><option>GBP</option><option>AED</option></select>
      <input name="valid_until" type="date" required/>
      <input name="terms" placeholder="Payment terms"/>
      <div><button type="button" onClick={() => setOpen(false)}>Cancel</button><button className="primary">Save quotation</button></div>
    </form>}
    {data.loading ? <div className="loading">Loading documents...</div> : <DataTable empty="No documents yet." rows={data.items} columns={[
    {key:"number",label:"Document"}, {key:"title",label:"Title"}, {key:"grand_total",label:"Total"}, {key:"status",label:"Status"}
  ]}/>}</>
}

function Invoices() {
  const data = useList("/invoices");
  const clients = useList("/clients");
  const [open,setOpen] = useState(false);
  async function createInvoice(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      const subtotal = Number(fd.get("amount"));
      await api.post("/invoices", {
        client_id: fd.get("client_id"),
        doc_date: new Date().toISOString(),
        due_date: new Date(`${fd.get("due_date")}T12:00:00`).toISOString(),
        currency: fd.get("currency"),
        billing_snapshot: {payment_terms: fd.get("terms")},
        subtotal,
        discount_total: 0,
        tax_total: 0,
        grand_total: subtotal,
      });
      setOpen(false);
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not create invoice.");
    }
  }
  return <><PageHeader title="Invoices" action="Add invoice" onAction={() => setOpen(true)}/>
    {open && <form className="inline-form" onSubmit={createInvoice}>
      <select name="client_id" required><option value="">Choose client</option>{clients.items.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
      <input name="amount" type="number" min="0.01" step="0.01" placeholder="Amount" required/>
      <select name="currency"><option>INR</option><option>USD</option><option>EUR</option><option>GBP</option><option>AED</option></select>
      <input name="due_date" type="date" required/>
      <input name="terms" placeholder="Payment terms"/>
      <div><button type="button" onClick={() => setOpen(false)}>Cancel</button><button className="primary">Save draft</button></div>
    </form>}
    {data.loading ? <div className="loading">Loading invoices...</div> : <DataTable empty="No invoices yet." rows={data.items} columns={[
    {key:"number",label:"Invoice"}, {key:"status",label:"Status"}, {key:"grand_total",label:"Amount"}, {key:"due_date",label:"Due"}
  ]}/>}</>
}

function Tickets() {
  const data = useList("/tickets");
  const [open,setOpen] = useState(false);
  async function createTicket(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      await api.post("/tickets", {
        requester_email: fd.get("email"),
        subject: fd.get("subject"),
        description: fd.get("description"),
        priority: fd.get("priority"),
      });
      setOpen(false);
      window.location.reload();
    } catch (err) {
      alert(err.response?.data?.detail?.message || "Could not create ticket.");
    }
  }
  return <><PageHeader title="Support tickets" action="Add ticket" onAction={() => setOpen(true)}/>
    {open && <form className="inline-form" onSubmit={createTicket}>
      <input name="email" type="email" placeholder="Requester email" required/>
      <input name="subject" placeholder="Subject" required/>
      <select name="priority"><option>Low</option><option>Medium</option><option>High</option><option>Urgent</option></select>
      <textarea name="description" placeholder="Describe the issue" required/>
      <div><button type="button" onClick={() => setOpen(false)}>Cancel</button><button className="primary">Create ticket</button></div>
    </form>}
    {data.loading ? <div className="loading">Loading tickets...</div> : <DataTable empty="No support tickets yet." rows={data.items} columns={[
    {key:"number",label:"Ticket"}, {key:"subject",label:"Subject"}, {key:"priority",label:"Priority"}, {key:"status",label:"Status"}
  ]}/>}</>
}

function SettingsPage() {
  const [settings,setSettings] = useState(null);
  const [message,setMessage] = useState("");
  useEffect(() => {
    api.get("/settings").then(r => setSettings(r.data)).catch(e => setMessage(e.response?.data?.detail?.message || "Could not load settings."));
  }, []);
  async function saveSettings(e) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      const {data} = await api.patch("/settings", {
        version: settings.version,
        name: fd.get("name"),
        country: fd.get("country"),
        state: fd.get("state"),
        timezone: fd.get("timezone"),
        base_currency: fd.get("base_currency"),
      });
      setSettings(data);
      setMessage("Settings saved.");
    } catch (err) {
      setMessage(err.response?.data?.detail?.message || "Could not save settings.");
    }
  }
  if (!settings) return <><PageHeader title="Settings"/><div className="loading">{message || "Loading settings..."}</div></>;
  return <><PageHeader title="Settings"/>
    <form className="settings-form" onSubmit={saveSettings}>
      <label>Company name<input name="name" defaultValue={settings.name} required/></label>
      <label>Country<input name="country" defaultValue={settings.country} required/></label>
      <label>State<input name="state" defaultValue={settings.state || ""}/></label>
      <label>Time zone<input name="timezone" defaultValue={settings.timezone}/></label>
      <label>Base currency<select name="base_currency" defaultValue={settings.base_currency}><option>INR</option><option>USD</option><option>EUR</option><option>GBP</option><option>AED</option></select></label>
      {message && <p className={message.includes("saved") ? "success" : "error-box"}>{message}</p>}
      <button className="primary" type="submit">Save settings</button>
    </form>
  </>
}

function Protected() {
  return localStorage.getItem("crm_access") ? <Shell/> : <Navigate to="/login"/>;
}

createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <Routes>
      <Route path="/login" element={<Login/>}/>
      <Route path="/app/*" element={<Protected/>}/>
      <Route path="*" element={<Navigate to="/login"/>}/>
    </Routes>
  </BrowserRouter>
);
