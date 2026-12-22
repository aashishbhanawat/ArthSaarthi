import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { verifyEmailChange } from '../services/userApi';

const VerifyEmailChangePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';
  const [status, setStatus] = useState<'verifying' | 'success' | 'error'>(
    token ? 'verifying' : 'error'
  );
  const [message, setMessage] = useState<string>(
    token ? 'Verifying your new email address...' : 'Missing verification token.'
  );

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const res = await verifyEmailChange(token);
        if (!active) return;
        setStatus('success');
        setMessage(res.msg);
      } catch (err: unknown) {
        if (!active) return;
        const axiosErr = err as { response?: { data?: { detail?: string } } };
        setStatus('error');
        setMessage(axiosErr.response?.data?.detail || 'Email verification failed.');
      }
    })();
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md card text-center space-y-4">
        <h2 className="text-2xl font-bold text-gray-900 dark:text-gray-100">
          Email Verification
        </h2>
        <div
          className={`px-4 py-3 rounded text-sm border ${
            status === 'success'
              ? 'bg-green-100 border-green-400 text-green-800'
              : status === 'error'
              ? 'bg-red-100 border-red-400 text-red-700'
              : 'bg-blue-50 border-blue-200 text-blue-800'
          }`}
          role="status"
        >
          {message}
        </div>
        <Link to="/login" className="btn btn-primary inline-block">
          Go to Sign in
        </Link>
      </div>
    </div>
  );
};

export default VerifyEmailChangePage;
