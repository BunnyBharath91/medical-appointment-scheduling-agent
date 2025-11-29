const formatDateTime = (value, timezone = 'Asia/Kolkata') => {
  if (!value) return 'To be announced';
  try {
    const date = new Date(value);
    // Format in the specified timezone (India)
    return date.toLocaleString('en-IN', {
      timeZone: timezone,
      weekday: 'long',
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    });
  } catch (e) {
    return 'Invalid date';
  }
};

const formatTime = (value, timezone = 'Asia/Kolkata') => {
  if (!value) return 'TBD';
  try {
    const date = new Date(value);
    return date.toLocaleTimeString('en-IN', {
      timeZone: timezone,
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    });
  } catch (e) {
    return 'TBD';
  }
};

const AppointmentConfirmation = ({ confirmation }) => {
  if (!confirmation) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-500 shadow-sm">
        Appointment confirmations will appear here once a visit is booked.
      </div>
    );
  }

  const details = confirmation.details || {};
  const timezone = details.timezone || 'Asia/Kolkata';
  const start = formatDateTime(details.start_time, timezone);
  const end = formatTime(details.end_time, timezone);

  return (
    <div className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-white to-emerald-50/30 p-6 xl:p-8 shadow-lg">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-6">
        <div className="flex-1 min-w-0">
          <p className="text-xs uppercase tracking-wide text-emerald-600 font-semibold">Appointment Confirmed</p>
          <h3 className="text-xl xl:text-2xl font-bold text-slate-900 mt-1 break-words">
            {confirmation.status === 'confirmed' ? '✓ Visit Confirmed' : '⏳ Pending Confirmation'}
          </h3>
        </div>
        <span className="rounded-full bg-emerald-100 text-emerald-700 px-3 xl:px-4 py-2 text-xs font-bold border border-emerald-200 whitespace-nowrap flex-shrink-0">
          {confirmation.booking_id}
        </span>
      </div>
      <div className="space-y-4">
        <div className="bg-white rounded-xl p-4 xl:p-5 border border-emerald-100">
          <div className="flex items-start gap-3">
            <div className="flex-shrink-0 w-10 h-10 xl:w-12 xl:h-12 rounded-lg bg-emerald-100 flex items-center justify-center">
              <svg className="w-5 h-5 xl:w-6 xl:h-6 text-emerald-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </div>
            <div className="flex-1">
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">Date & Time</dt>
              <dd className="text-base xl:text-lg font-semibold text-slate-900 break-words">
                {start} – {end}
              </dd>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl p-4 xl:p-5 border border-emerald-100">
          <div className="flex items-start gap-3">
            <div className="flex-shrink-0 w-10 h-10 xl:w-12 xl:h-12 rounded-lg bg-blue-100 flex items-center justify-center">
              <svg className="w-5 h-5 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="flex-1">
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">Confirmation Code</dt>
              <dd className="text-sm xl:text-base font-mono font-semibold text-slate-900 break-all">{confirmation.confirmation_code || 'Pending email confirmation'}</dd>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl p-4 xl:p-5 border border-emerald-100">
          <div className="flex items-start gap-3">
            <div className="flex-shrink-0 w-10 h-10 xl:w-12 xl:h-12 rounded-lg bg-purple-100 flex items-center justify-center">
              <svg className="w-5 h-5 xl:w-6 xl:h-6 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3.055 11H5a2 2 0 012 2v1a2 2 0 002 2 2 2 0 012 2v2.945M8 3.935V5.5A2.5 2.5 0 0010.5 8h.5a2 2 0 012 2 2 2 0 104 0 2 2 0 012-2h1.064M15 20.488V18a2 2 0 012-2h3.064M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="flex-1">
              <dt className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1">Timezone</dt>
              <dd className="text-base font-semibold text-slate-900">{timezone.replace('_', ' ')} (IST)</dd>
            </div>
          </div>
        </div>
      </div>
      {details.booking_url && (
        <div className="mt-4">
          <a
            href={details.booking_url}
            target="_blank"
            rel="noopener noreferrer"
            className="block w-full rounded-xl bg-sky-600 px-4 py-3 text-center text-sm font-semibold text-white shadow-sm transition hover:bg-sky-700"
          >
            Complete Booking in Calendly →
          </a>
        </div>
      )}
      <div className="mt-6 rounded-xl bg-gradient-to-r from-emerald-50 to-blue-50 border border-emerald-200 px-5 py-4">
        <div className="flex items-start gap-3">
          <svg className="w-5 h-5 text-emerald-600 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <div>
            <p className="text-sm font-semibold text-slate-900 mb-1">Important Reminders</p>
            <p className="text-sm text-slate-700 leading-relaxed">
              Please arrive 10 minutes early and bring your ID, insurance card, and medication list.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AppointmentConfirmation;
