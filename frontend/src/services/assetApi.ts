import apiClient from './api';
import {
  AssetDetailResponse,
  AssetForensicsResponse,
  AssetPriceHistoryResponse,
  AssetThesisPayload,
  AssetThesisResponse,
  AssetValuationQueryParams,
  AssetValuationResponse,
  MutualFundSearchResult,
  PriceRange,
} from '../types/asset';

export const searchMutualFunds = async (
  query: string
): Promise<MutualFundSearchResult[]> => {
  const response = await apiClient.get<MutualFundSearchResult[]>('/api/v1/assets/search-mf/', {
    params: { query: query.toLowerCase() },
  });
  return response.data;
};

export const getAssetDetail = async (assetId: string): Promise<AssetDetailResponse> => {
  const response = await apiClient.get<AssetDetailResponse>(`/api/v1/assets/${assetId}/detail`);
  return response.data;
};

export const getAssetPriceHistory = async (
  assetId: string,
  range: PriceRange = '1Y'
): Promise<AssetPriceHistoryResponse> => {
  const response = await apiClient.get<AssetPriceHistoryResponse>(
    `/api/v1/assets/${assetId}/history`,
    { params: { range } }
  );
  return response.data;
};

export const importAssetFinancialsExcel = async (
  assetId: string,
  file: File,
  source: 'screener' | 'trendlyne' = 'screener'
): Promise<{ status: string; source: string; periods_imported: number }> => {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('source', source);
  const response = await apiClient.post(
    `/api/v1/assets/${assetId}/financials/import`,
    formData,
    { headers: { 'Content-Type': 'multipart/form-data' } }
  );
  return response.data;
};

export const getAssetValuation = async (
  assetId: string,
  assumptions?: AssetValuationQueryParams
): Promise<AssetValuationResponse> => {
  const response = await apiClient.get<AssetValuationResponse>(
    `/api/v1/assets/${assetId}/valuation`,
    { params: assumptions }
  );
  return response.data;
};

export const getAssetForensics = async (
  assetId: string
): Promise<AssetForensicsResponse> => {
  const response = await apiClient.get<AssetForensicsResponse>(
    `/api/v1/assets/${assetId}/forensics`
  );
  return response.data;
};

export const getAssetThesis = async (
  assetId: string
): Promise<AssetThesisResponse> => {
  const response = await apiClient.get<AssetThesisResponse>(
    `/api/v1/assets/${assetId}/thesis`
  );
  return response.data;
};

export const saveAssetThesis = async (
  assetId: string,
  payload: AssetThesisPayload
): Promise<AssetThesisResponse> => {
  const response = await apiClient.put<AssetThesisResponse>(
    `/api/v1/assets/${assetId}/thesis`,
    payload
  );
  return response.data;
};
