import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, NavLink } from 'react-router-dom';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import {
  ShieldCheck, ArrowRight, ShieldAlert, CheckCircle2,
  XCircle, Clock, RefreshCw, Activity, Lock, Layers
} from 'lucide-react';
import { getAuthStats, getAuthHistory } from '../services/api';
import { useAuth } from '../auth/AuthContext';

function BiometricNodeCanvas() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let animationFrameId;
    let angle = 0;

    // 3D Icosahedron / Geodesic Sphere wireframe vertices
    const phi = (1 + Math.sqrt(5)) / 2;
    const rawVertices = [
      [-1,  phi, 0], [ 1,  phi, 0], [-1, -phi, 0], [ 1, -phi, 0],
      [0, -1,  phi], [0,  1,  phi], [0, -1, -phi], [0,  1, -phi],
      [ phi, 0, -1], [ phi, 0,  1], [-phi, 0, -1], [-phi, 0,  1],
    ].map(([x, y, z]) => {
      const len = Math.sqrt(x * x + y * y + z * z);
      return [x / len, y / len, z / len];
    });

    const edges = [
      [0, 11], [0, 5], [0, 1], [0, 7], [0, 10],
      [1, 5], [1, 9], [1, 8], [1, 7],
      [2, 11], [2, 4], [2, 3], [2, 6], [2, 10],
      [3, 4], [3, 9], [3, 8], [3, 6],
      [4, 5], [4, 9], [4, 11],
      [5, 9], [5, 11],
      [6, 7], [6, 8], [6, 10],
      [7, 8], [7, 10],
      [8, 9],
      [10, 11]
    ];

    const render = () => {
      angle += 0.012;
      const width = canvas.width;
      const height = canvas.height;
      const cx = width / 2;
      const cy = height / 2;
      const scale = Math.min(width, height) * 0.35;

      ctx.clearRect(0, 0, width, height);

      // Background gradient
      const bgGrad = ctx.createRadialGradient(cx, cy, 10, cx, cy, width * 0.6);
      bgGrad.addColorStop(0, '#0f172a');
      bgGrad.addColorStop(1, '#020617');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, width, height);

      // Rotating vertices
      const cosA = Math.cos(angle);
      const sinA = Math.sin(angle);
      const cosB = Math.cos(angle * 0.7);
      const sinB = Math.sin(angle * 0.7);

      const projected = rawVertices.map(([x, y, z]) => {
        // Rotate Y
        let x1 = x * cosA - z * sinA;
        let z1 = x * sinA + z * cosA;
        // Rotate X
        let y2 = y * cosB - z1 * sinB;
        let z2 = y * sinB + z1 * cosB;

        const distance = 2.4;
        const fov = 1 / (distance - z2 * 0.5);
        return {
          x: cx + x1 * scale * fov,
          y: cy + y2 * scale * fov,
          z: z2
        };
      });

      // Draw wireframe edges
      ctx.lineWidth = 1.2;
      edges.forEach(([i, j]) => {
        const p1 = projected[i];
        const p2 = projected[j];
        const alpha = Math.max(0.15, Math.min(0.9, (p1.z + p2.z) / 4 + 0.5));
        ctx.strokeStyle = `rgba(37, 99, 235, ${alpha})`;
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.stroke();
      });

      // Draw glowing central core
      const coreGrad = ctx.createRadialGradient(cx, cy, 2, cx, cy, scale * 0.4);
      coreGrad.addColorStop(0, 'rgba(56, 189, 248, 0.8)');
      coreGrad.addColorStop(0.5, 'rgba(37, 99, 235, 0.3)');
      coreGrad.addColorStop(1, 'rgba(37, 99, 235, 0)');
      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, scale * 0.4, 0, Math.PI * 2);
      ctx.fill();

      // Draw vertex nodes
      projected.forEach(p => {
        const nodeAlpha = Math.max(0.2, (p.z + 1) / 2);
        ctx.fillStyle = `rgba(96, 165, 250, ${nodeAlpha})`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2);
        ctx.fill();
      });

      animationFrameId = requestAnimationFrame(render);
    };

    render();

    return () => {
      cancelAnimationFrame(animationFrameId);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      width={320}
      height={192}
      className="w-full md:w-80 h-48 rounded-lg bg-slate-950 relative overflow-hidden shadow-inner"
    />
  );
}

export function DashboardPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [stats, setStats] = useState({
    total_attempts: 0,
    allowed_count: 0,
    blocked_count: 0,
    deepfake_attacks_count: 0,
    average_risk_score: 0.0
  });
  const [historyList, setHistoryList] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const [sRes, hRes] = await Promise.all([
        getAuthStats().catch(() => null),
        getAuthHistory().catch(() => null)
      ]);

      if (sRes) setStats(sRes);
      if (Array.isArray(hRes)) {
        setHistoryList(hRes);
      } else if (hRes?.history) {
        setHistoryList(hRes.history);
      }
    } catch (e) {
      console.warn("Could not load dashboard data:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const total = stats.total_attempts || 0;
  const deepfakes = stats.deepfake_attacks_count || 0;
  const allowed = stats.allowed_count || 0;
  const avgRisk = stats.average_risk_score || 0;

  return (
    <div className="flex h-screen bg-slate-50 text-slate-800 font-sans antialiased overflow-hidden">
      <Sidebar />

      <div className="flex-1 flex flex-col h-full overflow-hidden">
        <TopBar title="Security & Authentication Overview" />

        <main className="flex-1 overflow-y-auto p-6 md:p-8 space-y-6">

          {/* Primary Action Banner */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 text-xs font-semibold border border-blue-200">
                <ShieldCheck className="w-3.5 h-3.5 text-blue-600" />
                <span>Nivora Zero-Trust Engine Active</span>
              </div>
              <h2 className="text-xl font-bold text-slate-900 mt-2">Welcome, {user?.name || 'Security Operator'}</h2>
              <p className="text-xs text-slate-500 mt-1 max-w-xl">
                Ready for verification? Execute the continuous 5-module verification pipeline across Face Identity, Liveness Detection, Voice Biometrics, Deepfake Defense, and Final Authorization.
              </p>
            </div>
            <button
              onClick={() => navigate('/auth')}
              className="inline-flex items-center gap-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-sm transition shrink-0"
            >
              <span>Start Live Verification</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* METRICS GRID - Built with Real Backend Data */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm relative overflow-hidden">
              <p className="text-xs font-medium text-slate-500">Total Verification Attempts</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{total}</p>
              <span className="text-xs text-emerald-600 font-medium mt-2 inline-block">
                {allowed} authorized ({total > 0 ? Math.round((allowed / total) * 100) : 100}%)
              </span>
            </div>

            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm relative overflow-hidden">
              <p className="text-xs font-medium text-slate-500">Deepfakes & Spoofs Blocked</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{deepfakes}</p>
              <span className="text-xs text-rose-600 font-medium mt-2 inline-block">
                High-confidence defense catches
              </span>
            </div>

            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm relative overflow-hidden">
              <p className="text-xs font-medium text-slate-500">Average Risk Score</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{avgRisk} <span className="text-xs font-normal text-slate-400">/ 100</span></p>
              <span className="text-xs text-slate-600 font-medium mt-2 inline-block">
                {avgRisk <= 35 ? 'Low Risk Baseline' : avgRisk <= 70 ? 'Moderate Alert' : 'High Threat Policy'}
              </span>
            </div>

            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm relative overflow-hidden">
              <p className="text-xs font-medium text-slate-500">Enrolled Modalities</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">Face + Voice</p>
              <span className="text-xs text-blue-600 font-medium mt-2 inline-block">
                AES-256-GCM AEAD Encrypted
              </span>
            </div>
          </div>

          {/* 3D BIOMETRIC NODE PREVIEW CONTAINER (Matching Reference Design) */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 flex flex-col md:flex-row items-center justify-between gap-6">
            <div className="max-w-md">
              <h3 className="text-sm font-semibold text-slate-900">Zero-Trust Cryptographic Core</h3>
              <p className="text-xs text-slate-500 mt-1.5 leading-relaxed">
                Real-time mathematical fusion of multi-modal liveness vectors, 512-d facial embedding verification, ECAPA-TDNN speaker features, and lattice-enhanced deepfake mitigation paths.
              </p>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <span className="px-2.5 py-1 bg-blue-50 text-blue-700 rounded text-xs font-medium border border-blue-100">
                  AES-256-GCM AEAD
                </span>
                <span className="px-2.5 py-1 bg-emerald-50 text-emerald-700 rounded text-xs font-medium border border-emerald-100">
                  Dilithium-5 PQC Signed
                </span>
                <span className="px-2.5 py-1 bg-slate-100 text-slate-700 rounded text-xs font-medium border border-slate-200">
                  5-Minute Session Expiry
                </span>
              </div>
            </div>
            <BiometricNodeCanvas />
          </div>

          {/* RECENT VERIFICATION AUDIT LOGS TABLE */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Recent Verification Audit Logs</h3>
                <p className="text-xs text-slate-500">Real-time cryptographic audit trail of all authentication attempts</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={loadData}
                  className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition"
                  title="Refresh"
                >
                  <RefreshCw className="w-4 h-4" />
                </button>
                <NavLink
                  to="/history"
                  className="px-3 py-1.5 text-xs font-medium bg-slate-900 text-white rounded-lg hover:bg-slate-800 transition shadow-xs"
                >
                  View All Logs
                </NavLink>
              </div>
            </div>

            {loading ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading audit trail...</div>
            ) : historyList.length === 0 ? (
              <div className="p-12 text-center">
                <div className="w-10 h-10 bg-slate-100 text-slate-400 rounded-full flex items-center justify-center mx-auto mb-2">
                  <Clock className="w-5 h-5" />
                </div>
                <p className="text-xs font-medium text-slate-700">No verification attempts recorded yet</p>
                <p className="text-[11px] text-slate-500 mt-0.5">Start an authentication attempt to view live audit records.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-slate-50 text-slate-500 border-b border-slate-200 uppercase tracking-wider font-medium text-[11px]">
                      <th className="px-6 py-3">Session / ID</th>
                      <th className="px-6 py-3">User / Identity</th>
                      <th className="px-6 py-3">Risk Level</th>
                      <th className="px-6 py-3">Decision</th>
                      <th className="px-6 py-3 text-right">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-slate-700">
                    {historyList.slice(0, 5).map((log, idx) => {
                      const isAllow = (log.decision === 'ALLOW' || log.decision === 'AUTHENTICATED');
                      const riskVal = log.risk_score != null ? log.risk_score : 15;
                      return (
                        <tr key={log.id || log.session_id || idx} className="hover:bg-slate-50/60 transition">
                          <td className="px-6 py-3.5 font-mono text-[11px] text-slate-600">
                            #{String(log.session_id || log.id || '').substring(0, 12)}
                          </td>
                          <td className="px-6 py-3.5 font-medium text-slate-900">
                            {log.email || log.user_id || 'Operational Probe'}
                          </td>
                          <td className="px-6 py-3.5">
                            <span className={riskVal <= 35 ? 'text-emerald-600 font-semibold' : riskVal <= 70 ? 'text-amber-600 font-semibold' : 'text-rose-600 font-semibold'}>
                              {riskVal} ({log.risk_level || (riskVal <= 35 ? 'Low' : 'High')})
                            </span>
                          </td>
                          <td className="px-6 py-3.5">
                            <span className={`inline-flex px-2 py-0.5 rounded text-[11px] font-semibold border ${
                              isAllow
                                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                : 'bg-rose-50 text-rose-700 border-rose-200'
                            }`}>
                              {isAllow ? 'Passed' : 'Rejected'}
                            </span>
                          </td>
                          <td className="px-6 py-3.5 text-right text-slate-500 text-[11px]">
                            {log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : 'Recent'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

        </main>
      </div>
    </div>
  );
}

export default DashboardPage;
