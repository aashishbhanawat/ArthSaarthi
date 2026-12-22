import React, { useState } from 'react';
import { requestEmailChange } from '../../services/userApi';
import { useAuth } from '../../context/AuthContext';
import LoadingButton from '../common/LoadingButton';

const ChangeEmailForm: React.FC = () => {
  const { user, deploymentMode } = useAuth();
  const [newEmail, setNewEmail] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (deploymentMode === 'desktop') {
    return null;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setMessage(null);
    setError(null);
    setIsLoading(true);
    try {
      const res = await requestEmailChange(newEmail.trim(), currentPassword);
      setMessage(res.msg);
      setNewEmail('');
      setCurrentPassword('');
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      setError(axiosErr.response?.data?.detail || 'Failed to request email change.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-lg shadow-sm border border-gray-200 dark:border-gray-700 p-6">
      <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-1">
        Change Login Email
      </h3>
      <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
        Current email: <span className="font-medium">{user?.email}</span>. Your existing
        email stays active until you verify the new address.
      </p>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="form-group">
          <label htmlFor="new-login-email" className="form-label">
            New Email Address
          </label>
          <input
            id="new-login-email"
            type="email"
            required
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            className="form-input"
            disabled={isLoading}
          />
        </div>

        <div className="form-group">
          <label htmlFor="email-change-password" className="form-label">
            Current Password
          </label>
          <input
            id="email-change-password"
            type="password"
            required
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            className="form-input"
            disabled={isLoading}
          />
        </div>

        {message && (
          <div className="bg-green-100 border border-green-400 text-green-800 px-3 py-2 rounded text-sm" role="status">
            {message}
          </div>
        )}
        {error && (
          <div className="bg-red-100 border border-red-400 text-red-700 px-3 py-2 rounded text-sm" role="alert">
            {error}
          </div>
        )}

        <LoadingButton
          type="submit"
          className="btn btn-primary btn-sm"
          isLoading={isLoading}
          loadingText="Sending Verification..."
        >
          Request Email Change
        </LoadingButton>
      </form>
    </div>
  );
};

export default ChangeEmailForm;
