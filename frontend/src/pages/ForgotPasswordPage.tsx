import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { requestPasswordRecovery } from '../services/userApi';
import LoadingButton from '../components/common/LoadingButton';

const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setIsLoading(true);
    try {
      const res = await requestPasswordRecovery(email.trim());
      setMessage(res.msg);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(axiosErr.response?.data?.detail || 'Could not process password recovery request.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md card">
        <h2 className="text-center text-2xl font-bold text-gray-900 dark:text-gray-100 mb-2">
          Forgot Password
        </h2>
        <p className="text-center text-sm text-gray-600 dark:text-gray-400 mb-6">
          Enter your registered email address to receive a password reset link.
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="form-group">
            <label htmlFor="recovery-email" className="form-label">
              Email address
            </label>
            <input
              id="recovery-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="form-input"
              disabled={isLoading}
            />
          </div>

          {message && (
            <div className="bg-green-100 border border-green-400 text-green-800 px-4 py-3 rounded text-sm" role="status">
              {message}
            </div>
          )}

          {error && (
            <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded text-sm" role="alert">
              {error}
            </div>
          )}

          <LoadingButton
            type="submit"
            className="w-full btn btn-primary"
            isLoading={isLoading}
            loadingText="Sending..."
          >
            Send Reset Link
          </LoadingButton>
        </form>

        <div className="mt-4 text-center">
          <Link to="/login" className="text-sm text-blue-600 hover:underline dark:text-blue-400">
            Back to Sign in
          </Link>
        </div>
      </div>
    </div>
  );
};

export default ForgotPasswordPage;
