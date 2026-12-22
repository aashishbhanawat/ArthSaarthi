/* eslint-disable testing-library/no-node-access */
import { Capacitor } from '@capacitor/core';
import apiClient from './api';
import PythonBackend from '../plugins/PythonBackend';
import { User, UserUpdateMe, UserPasswordChange } from '../types/user';
import { Msg } from '../types/msg';

export const updateProfile = async (data: UserUpdateMe): Promise<User> => {
  const response = await apiClient.put<User>('/api/v1/users/me', data);
  return response.data;
};

export const changePassword = async (data: UserPasswordChange): Promise<Msg> => {
  const response = await apiClient.post<Msg>('/api/v1/auth/me/change-password', data);
  return response.data;
};

export const requestPasswordRecovery = async (email: string): Promise<Msg> => {
  const response = await apiClient.post<Msg>(
    `/api/v1/auth/password-recovery/${encodeURIComponent(email)}`
  );
  return response.data;
};

export const resetPassword = async (token: string, new_password: string): Promise<Msg> => {
  const response = await apiClient.post<Msg>('/api/v1/auth/reset-password/', {
    token,
    new_password,
  });
  return response.data;
};

export const requestEmailChange = async (
  new_email: string,
  current_password: string
): Promise<Msg> => {
  const response = await apiClient.post<Msg>('/api/v1/users/me/email-change-request', {
    new_email,
    current_password,
  });
  return response.data;
};

export const verifyEmailChange = async (token: string): Promise<Msg> => {
  const response = await apiClient.post<Msg>('/api/v1/auth/verify-email-change', { token });
  return response.data;
};

const readBlobAsText = (blob: Blob): Promise<string> => {
  if (typeof blob.text === 'function') {
    return blob.text();
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ''));
    reader.onerror = () => reject(reader.error ?? new Error('Failed to read blob'));
    reader.readAsText(blob);
  });
};

export const downloadBackup = async (): Promise<string | void> => {
  const response = await apiClient.get('/api/v1/users/me/backup', {
    responseType: 'blob',
  });

  const contentDisposition = response.headers['content-disposition'];
  let filename = 'arthsaarthi_backup.json';
  if (contentDisposition) {
    const match = contentDisposition.match(/filename="?([^"]+)"?/);
    if (match && match[1]) {
      filename = match[1];
    }
  }

  if (Capacitor.isNativePlatform()) {
    let content: string;
    if (typeof response.data === 'string') {
      content = response.data;
    } else if (response.data instanceof Blob) {
      content = await readBlobAsText(response.data);
    } else {
      content = JSON.stringify(response.data);
    }
    const res = await PythonBackend.saveFileToDownloads({
      filename,
      content,
      mimeType: 'application/json',
    });
    return res.location;
  }

  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
};

export const restoreBackup = async (file: File): Promise<void> => {
  const formData = new FormData();
  formData.append('file', file);
  await apiClient.post('/api/v1/users/me/restore', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
};
