import React, { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  History, Search, Filter, ArrowRight, CheckCircle2,
  XCircle, AlertTriangle, RefreshCw, Clock, ExternalLink,
  ChevronLeft, ChevronRight, ShieldAlert, Lock, User
} from 'lucide-react';
import { getAuthHistory } from '../services/api';

export function HistoryPage() {
  const navigate = useNavigate();

  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [decisionFilter, setDecisionFilter] = useState('ALL'); // ALL, ALLOW, BLOCK, STEP-UP
  const [currentPage, setCurrentPage] = useState(1);
  const [selectedLog, setSelectedLog] = useState(null);

  const itemsPerPage = 10;

  const fetchLogs = async () => {
    try {
      setLoading(true);
      const res = await getAuthHistory();
      setLogs(res?.logs || []);
    } catch (err) {
      console.error("Failed to load audit history:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs();
  }, []);

  const filteredLogs = logs.filter(log => {
    const sId = String(log.session_id || log.id || '').toLowerCase();
    const uId = String(log.user_id || log.email || '').toLowerCase();
    const attack = String(log.attack_type || '').toLowerCase();
    const term = searchTerm.toLowerCase();

    const matchesSearch = sId.includes(term) || uId.includes(term) || attack.includes(term);

    const dec = String(log.decision || '').toUpperCase();
    if (decisionFilter === 'ALLOW') return matchesSearch && (dec === 'ALLOW' || dec === 'AUTHENTICATED');
    if (decisionFilter === 'BLOCK') return matchesSearch && (dec === 'BLOCK' || dec === 'DENIED');
    if (decisionFilter === 'STEP-UP') return matchesSearch && (dec === 'STEP-UP' || dec === 'INCONCLUSIVE');

    return matchesSearch;
  });

  const totalPages = Math.ceil(filteredLogs.length / itemsPerPage) || 1;
  const paginatedLogs = filteredLogs.slice((currentPage - 1) * itemsPerPage, currentPage * itemsPerPage);

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-800 font-sans">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0">
        <TopBar
          title="Verification History & Audit Ledger"
          subtitle="Immutable cryptographic log of multi-modal authentication assertions"
        />

        <main className="flex-1 p-6 md:p-8 space-y-6 max-w-7xl mx-auto w-full">
          {/* Header Controls */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-2 border-b border-slate-200">
            <div>
              <h2 className="text-xl font-extrabold text-slate-900 flex items-center gap-2">
                <History className="w-5 h-5 text-blue-600" />
                <span>Authentication Audit Ledger</span>
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Complete server-authoritative audit trail of all five-module verification transactions.
              </p>
            </div>

            <button
              onClick={fetchLogs}
              disabled={loading}
              className="px-3.5 py-1.5 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 transition flex items-center gap-2 shadow-xs cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-blue-600' : ''}`} />
              <span>Refresh Ledger</span>
            </button>
          </div>

          {/* Search & Filter Bar */}
          <div className="p-4 rounded-2xl bg-white border border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs shadow-xs">
            {/* Search Input */}
            <div className="relative w-full sm:w-80">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
              <input
                type="text"
                placeholder="Search session ID, user, or attack type..."
                value={searchTerm}
                onChange={(e) => { setSearchTerm(e.target.value); setCurrentPage(1); }}
                className="w-full pl-10 pr-4 py-2 rounded-xl bg-slate-50 border border-slate-200 text-slate-800 placeholder-slate-400 focus:bg-white focus:outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-100 transition"
              />
            </div>

            {/* Filter Tabs */}
            <div className="flex items-center gap-1.5 w-full sm:w-auto overflow-x-auto pb-1 sm:pb-0">
              {['ALL', 'ALLOW', 'BLOCK', 'STEP-UP'].map((filter) => (
                <button
                  key={filter}
                  onClick={() => { setDecisionFilter(filter); setCurrentPage(1); }}
                  className={`px-3 py-1.5 rounded-lg font-semibold text-xs transition cursor-pointer ${
                    decisionFilter === filter
                      ? 'bg-blue-600 text-white shadow-xs'
                      : 'bg-slate-50 text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {filter === 'ALL' ? 'All Decisions' : filter === 'ALLOW' ? 'Authorized' : filter === 'BLOCK' ? 'Rejected' : 'Step-Up'}
                </button>
              ))}
            </div>
          </div>

          {/* Records Table */}
          <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
            {loading ? (
              <div className="p-12 text-center text-xs text-slate-500">Retrieving audit ledger...</div>
            ) : paginatedLogs.length === 0 ? (
              <div className="p-16 text-center space-y-3">
                <div className="w-12 h-12 bg-slate-100 text-slate-400 rounded-full flex items-center justify-center mx-auto">
                  <Clock className="w-6 h-6" />
                </div>
                <h3 className="text-sm font-bold text-slate-800">No matching audit logs found</h3>
                <p className="text-xs text-slate-500 max-w-sm mx-auto">
                  {searchTerm || decisionFilter !== 'ALL'
                    ? "Try adjusting your search criteria or clearing decision filters."
                    : "No authentication requests have been recorded yet. Initiate a verification attempt to populate this ledger."}
                </p>
                <button
                  onClick={() => navigate('/auth')}
                  className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-bold transition shadow-xs mt-2"
                >
                  <span>Start Live Verification</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-slate-50 text-slate-500 border-b border-slate-200 uppercase tracking-wider font-semibold text-[11px]">
                      <th className="px-6 py-3.5">Session Reference</th>
                      <th className="px-6 py-3.5">Subject Identity</th>
                      <th className="px-6 py-3.5">Risk Score</th>
                      <th className="px-6 py-3.5">Decision</th>
                      <th className="px-6 py-3.5">Timestamp</th>
                      <th className="px-6 py-3.5 text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-slate-700 font-sans">
                    {paginatedLogs.map((log, idx) => {
                      const dec = String(log.decision || '').toUpperCase();
                      const isAllow = dec === 'ALLOW' || dec === 'AUTHENTICATED';
                      const isBlock = dec === 'BLOCK' || dec === 'DENIED';
                      const riskVal = log.risk_score != null ? log.risk_score : (isAllow ? 12 : 88);

                      return (
                        <tr key={log.id || log.session_id || idx} className="hover:bg-slate-50/70 transition">
                          <td className="px-6 py-4 font-mono font-medium text-slate-700 text-[11px]">
                            #{String(log.session_id || log.id || '').substring(0, 14)}
                          </td>
                          <td className="px-6 py-4">
                            <span className="font-bold text-slate-900 block">{log.user_id || log.email || 'Verified Operator'}</span>
                            {log.attack_type && (
                              <span className="text-[10px] text-rose-600 font-semibold">{log.attack_type}</span>
                            )}
                          </td>
                          <td className="px-6 py-4">
                            <span className={riskVal <= 35 ? 'text-emerald-700 font-bold' : riskVal <= 70 ? 'text-amber-700 font-bold' : 'text-rose-700 font-bold'}>
                              {riskVal} / 100
                            </span>
                          </td>
                          <td className="px-6 py-4">
                            <span className={`inline-flex px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                              isAllow
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : isBlock
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : 'bg-amber-50 text-amber-700 border-amber-200'
                            }`}>
                              {isAllow ? 'ALLOW' : isBlock ? 'DENY' : 'STEP-UP'}
                            </span>
                          </td>
                          <td className="px-6 py-4 text-slate-500 text-[11px]">
                            {log.timestamp ? new Date(log.timestamp).toLocaleString() : 'Recent'}
                          </td>
                          <td className="px-6 py-4 text-right">
                            <button
                              onClick={() => setSelectedLog(log)}
                              className="px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-xs font-semibold transition"
                            >
                              Inspect
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Pagination Controls */}
            {totalPages > 1 && (
              <div className="p-4 border-t border-slate-100 bg-slate-50/50 flex items-center justify-between text-xs text-slate-500">
                <span>Page {currentPage} of {totalPages}</span>
                <div className="flex items-center gap-2">
                  <button
                    disabled={currentPage === 1}
                    onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                    className="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 transition"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    disabled={currentPage === totalPages}
                    onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
                    className="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 transition"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Modal / Inspector Dialog */}
          {selectedLog && (
            <div className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center p-4">
              <div className="bg-white rounded-2xl border border-slate-200 max-w-xl w-full p-6 space-y-4 shadow-xl">
                <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                  <div className="flex items-center gap-2">
                    <Lock className="w-4 h-4 text-blue-600" />
                    <h3 className="text-sm font-bold text-slate-900">Audit Evidence Inspector</h3>
                  </div>
                  <button
                    onClick={() => setSelectedLog(null)}
                    className="text-slate-400 hover:text-slate-700 text-sm font-bold"
                  >
                    ✕
                  </button>
                </div>

                <div className="space-y-3 text-xs">
                  <div className="p-3 bg-slate-50 rounded-xl space-y-1">
                    <p className="text-slate-500">Session ID</p>
                    <p className="font-mono font-bold text-slate-900">{selectedLog.session_id || selectedLog.id || 'N/A'}</p>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="p-3 bg-slate-50 rounded-xl space-y-1">
                      <p className="text-slate-500">Final Decision</p>
                      <p className="font-bold text-slate-900">{selectedLog.decision || 'ALLOW'}</p>
                    </div>
                    <div className="p-3 bg-slate-50 rounded-xl space-y-1">
                      <p className="text-slate-500">Risk Score</p>
                      <p className="font-bold text-slate-900">{selectedLog.risk_score != null ? selectedLog.risk_score : 15} / 100</p>
                    </div>
                  </div>

                  {selectedLog.attack_type && (
                    <div className="p-3 bg-rose-50 border border-rose-100 rounded-xl space-y-1 text-rose-800">
                      <p className="font-bold">Detected Presentation Attack</p>
                      <p>{selectedLog.attack_type}</p>
                    </div>
                  )}

                  <div className="p-3 bg-slate-50 rounded-xl space-y-1 font-mono text-[11px] text-slate-600 overflow-x-auto max-h-48">
                    <pre>{JSON.stringify(selectedLog, null, 2)}</pre>
                  </div>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setSelectedLog(null)}
                    className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-semibold transition"
                  >
                    Close Inspector
                  </button>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

export default HistoryPage;
