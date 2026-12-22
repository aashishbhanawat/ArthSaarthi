import apiClient from './api';
import {
    ImportSession,
    ImportSessionPreview,
    ImportSessionCommit,
    AssetAliasCreate,
    FDImportPreview,
    FDImportCommit,
    SyncToken,
    SyncTokenCreated,
    ExtensionSyncStatus,
    ExtensionSyncPayloadItem,
    ExtensionSyncResponse,
} from '../types/import';
import { Msg } from '../types/msg';

export const createImportSession = async (
    portfolioId: string,
    source_type: string,
    file: File,
    password?: string
): Promise<ImportSession> => {
    const formData = new FormData();
    formData.append('portfolio_id', portfolioId);
    formData.append('source_type', source_type);
    formData.append('file', file);
    if (password) {
        formData.append('password', password);
    }

    const response = await apiClient.post(
        `/api/v1/import-sessions/`,
        formData,
        {
            headers: { 'Content-Type': 'multipart/form-data' },
        }
    );
    return response.data;
};

export const createFDImportSession = async (
    portfolioId: string,
    source_type: string,
    file: File,
    password?: string
): Promise<ImportSession> => {
    const formData = new FormData();
    formData.append('portfolio_id', portfolioId);
    formData.append('source_type', source_type);
    formData.append('file', file);
    if (password) {
        formData.append('password', password);
    }

    const response = await apiClient.post(
        `/api/v1/import-sessions/fd`,
        formData,
        {
            headers: { 'Content-Type': 'multipart/form-data' },
        }
    );
    return response.data;
};

export const getImportSession = async (sessionId: string): Promise<ImportSession> => {
    const response = await apiClient.get(`/api/v1/import-sessions/${sessionId}`);
    return response.data;
};

export const getImportSessionPreview = async (
    sessionId: string,
    aliasesToCreate: AssetAliasCreate[]
): Promise<ImportSessionPreview> => {
    // Use POST to send the pending aliases in the request body
    const response = await apiClient.post(`/api/v1/import-sessions/${sessionId}/preview`, aliasesToCreate);
    return response.data;
};

export const getFDImportSessionPreview = async (
    sessionId: string
): Promise<FDImportPreview> => {
    const response = await apiClient.post(`/api/v1/import-sessions/${sessionId}/fd-preview`);
    return response.data;
};

export const commitImportSession = async (
    sessionId: string,
    commitPayload: ImportSessionCommit
): Promise<Msg> => {
    const response = await apiClient.post(
        `/api/v1/import-sessions/${sessionId}/commit`,
        commitPayload
    );
    return response.data;
};

export const commitFDImportSession = async (
    sessionId: string,
    commitPayload: FDImportCommit
): Promise<Msg> => {
    const response = await apiClient.post(
        `/api/v1/import-sessions/${sessionId}/fd-commit`,
        commitPayload
    );
    return response.data;
};

export const getSyncTokens = async (): Promise<SyncToken[]> => {
    const response = await apiClient.get('/api/v1/auth/sync-tokens');
    return response.data;
};

export const createSyncToken = async (name: string): Promise<SyncTokenCreated> => {
    const response = await apiClient.post('/api/v1/auth/sync-tokens', { name });
    return response.data;
};

export const revokeSyncToken = async (tokenId: string): Promise<Msg> => {
    const response = await apiClient.delete(`/api/v1/auth/sync-tokens/${tokenId}`);
    return response.data;
};

export const getExtensionSyncStatus = async (
    brokerName: string
): Promise<ExtensionSyncStatus> => {
    const response = await apiClient.get('/api/v1/import-sessions/extension/status', {
        params: { broker_name: brokerName },
    });
    return response.data;
};

export const syncExtensionTransactions = async (payload: {
    broker_name: string;
    transactions: ExtensionSyncPayloadItem[];
    default_portfolio_id?: string | null;
    from_date?: string | null;
    to_date?: string | null;
}): Promise<ExtensionSyncResponse> => {
    const response = await apiClient.post(
        '/api/v1/import-sessions/extension/sync',
        payload
    );
    return response.data;
};