import ChatInterface from './components/ChatInterface.jsx';

const App = () => {
  return (
    <main className="min-h-screen bg-slate-50">
      <header className="bg-gradient-to-r from-emerald-600 to-sky-600 shadow-lg">
        <div className="mx-auto max-w-5xl px-6 py-6">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-10 h-10 rounded-lg bg-white/20 backdrop-blur-sm flex items-center justify-center">
              <svg className="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <p className="text-sm font-bold uppercase tracking-wide text-white/90">
              HealthCare Plus Clinic
            </p>
          </div>
          <h1 className="text-3xl font-bold text-white mb-2">Medical Appointment Scheduling Agent</h1>
          <p className="text-sm text-white/80">
            Intelligent assistant for booking visits, answering FAQs, and managing reschedules.
          </p>
        </div>
      </header>
      <section className="mx-auto mt-8 max-w-5xl xl:max-w-7xl 2xl:max-w-[1400px] px-6 pb-12">
        <ChatInterface />
      </section>
    </main>
  );
};

export default App;
