/**
 * TypeScript definitions for the PythonBackend Capacitor plugin.
 *
 * This plugin bridges the React frontend to the Python/FastAPI backend
 * running on Android via Chaquopy. It mirrors the Electron IPC pattern
 * (window.electronAPI.getApiConfig()) but uses Capacitor's native bridge.
 */
import { registerPlugin } from '@capacitor/core';

export interface ApiConfig {
  host: string;
  port: number;
}

export interface BackendStatus {
  running: boolean;
  port: number;
}

export interface PythonBackendPlugin {
  /**
   * Get the API configuration (host and port) for the local backend.
   * This call blocks until the backend is ready (health check passes).
   */
  getApiConfig(): Promise<ApiConfig>;

  /**
   * Get the current backend service status.
   */
  getBackendStatus(): Promise<BackendStatus>;

  /**
   * Enable daily background snapshots via Android WorkManager
   */
  enableDailySnapshot(): Promise<{success: boolean}>;

  /**
   * Disable daily background snapshots
   */
  disableDailySnapshot(): Promise<{success: boolean}>;

  /**
   * Save a file directly to the Android Downloads folder
   */
  saveFileToDownloads(options: {
    filename: string;
    content: string;
    mimeType?: string;
  }): Promise<{ success: boolean; location: string }>;
}

const PythonBackend = registerPlugin<PythonBackendPlugin>('PythonBackend');

export default PythonBackend;
