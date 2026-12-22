export { };

export interface BrokerSyncAdapterInfo {
  id: string;
  label: string;
  loginUrl: string;
  hint: string;
  supportsExtract: boolean;
}

export interface BrokerSyncExtractResult {
  loggedIn: boolean;
  error: string | null;
  transactions: Array<{
    transaction_date: string;
    ticker_symbol: string;
    transaction_type: string;
    quantity: number;
    price_per_unit: number;
    fees?: number;
    isin?: string | null;
    name?: string | null;
    portfolio_id?: string | null;
  }>;
  rawCount: number;
}

declare global {
  interface Window {
    electronAPI?: {
      getApiConfig: () => Promise<{ host: string; port: number }>;
      openUserGuide: (sectionId?: string) => Promise<void>;
      // Update notification API
      checkForUpdates: () => Promise<{
        available: boolean;
        version?: string;
        url?: string;
        name?: string;
        error?: string;
      }>;
      openReleasePage: (url: string) => Promise<void>;
      getAppVersion: () => Promise<string>;
      // Built-in Desktop Broker Sync API
      getBrokerSyncAdapters?: () => Promise<BrokerSyncAdapterInfo[]>;
      openBrokerSyncWindow?: (
        payload: string | { brokerId: string; fromDate?: string; toDate?: string }
      ) => Promise<{ ok: boolean; url: string; title: string }>;
      extractBrokerSyncTrades?: (payload: {
        brokerId: string;
        fromDate: string;
        toDate: string;
      }) => Promise<BrokerSyncExtractResult>;
      onBrokerSyncResult?: (
        callback: (data: {
          brokerId: string;
          fromDate: string;
          toDate: string;
          transactions: BrokerSyncExtractResult['transactions'];
        }) => void
      ) => () => void;
    };
  }
}
