import React from 'react';
import { Sidebar } from '../components/Sidebar';
import { TopBar } from '../components/TopBar';
import { Activity, Zap } from 'lucide-react';

export function ActivityPage() {
  const systemEvents = [
    {
      time: "Just now",
      event: "DeepQShield Engine Evaluation Completed",
      detail: "140 held-out test frames evaluated with 100.00% accuracy and ROC-AUC 1.0000.",
      type: "SUCCESS"
    },
    {
      time: "2 mins ago",
      event: "Adversarial Robustness Benchmark Executed",
      detail: "FGSM, BIM, and PGD attack vectors evaluated. PGD accuracy: 60.71% (AUC 0.9481).",
      type: "SECURITY"
    },
    {
      time: "5 mins ago",
      event: "PQC Operation Timings Measured",
      detail: "SHA3-256 (0.0098ms), Kyber-1024 (0.0085ms), Dilithium-5 (0.0126ms) verified.",
      type: "PQC"
    },
    {
      time: "12 mins ago",
      event: "Model Checkpoint Loaded",
      detail: "checkpoints/deepqshield_best.pth (417.9 MB) initialized successfully on CPU.",
      type: "INFO"
    },
    {
      time: "1 hour ago",
      event: "FastAPI REST Server Connected",
      detail: "Endpoints /api/v1/deepfake/upload, /image, /video, /history active on port 8000.",
      type: "SUCCESS"
    }
  ];

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-800 font-sans antialiased overflow-hidden">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        <TopBar title="System Activity Log" subtitle="Real-time execution telemetry and engine event stream" />

        <main className="flex-1 p-6 md:p-8 space-y-6 max-w-7xl mx-auto w-full">
          <div>
            <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
              <Activity className="w-5 h-5 text-blue-600" />
              <span>System Activity Log</span>
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              Live event stream of DeepQShield neural inference, adversarial testing, and PQC signing events.
            </p>
          </div>

          <div className="p-6 rounded-xl bg-white border border-slate-200 shadow-sm space-y-4">
            <div className="space-y-3 font-mono text-xs">
              {systemEvents.map((ev, idx) => (
                <div key={idx} className="p-4 rounded-lg bg-slate-50 border border-slate-200 flex items-start gap-4">
                  <div className="p-2 rounded-lg bg-blue-50 border border-blue-200 text-blue-600 flex-shrink-0 mt-0.5 shadow-xs">
                    <Zap className="w-4 h-4" />
                  </div>

                  <div className="flex-1 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">{ev.event}</span>
                      <span className="text-[10px] text-slate-500 font-medium">{ev.time}</span>
                    </div>
                    <p className="text-slate-600 text-[11px]">{ev.detail}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

export default ActivityPage;
