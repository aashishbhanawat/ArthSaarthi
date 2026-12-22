import { Portfolio } from './portfolio';
import { User } from './user';

export interface ImportSession {
    id: string;
    user_id: string;
    portfolio_id: string;
    file_name: string;
    file_path: string;
    source: string;
    parsed_file_path: string | null;
    status: 'PENDING' | 'PARSING' | 'PARSED' | 'COMMITTING' | 'COMPLETED' | 'FAILED';
    error_message: string | null;
    created_at: string;
    updated_at: string;
    user: User;
    portfolio: Portfolio;
}

export interface ParsedTransaction {
    transaction_date: string;
    ticker_symbol: string;
    transaction_type: 'BUY' | 'SELL';
    quantity: number;
    price_per_unit: number;
    fees: number;
    isin?: string | null;
    name?: string | null;
    portfolio_id?: string | null;
    duplicate_portfolio_ids?: string[];
}

export interface SyncToken {
    id: string;
    name: string;
    token_prefix: string;
    scope: string;
    last_used_at?: string | null;
    expires_at?: string | null;
    revoked_at?: string | null;
    created_at: string;
}

export interface SyncTokenCreated extends SyncToken {
    raw_token: string;
}

export interface ExtensionSyncStatus {
    broker_name: string;
    last_synced_date: string | null;
    last_synced_at: string | null;
    recommended_from_date: string;
    recommended_to_date: string;
    portfolios: { id: string; name: string }[];
    holding_portfolio_hints: Record<string, string>;
}

export interface ExtensionSyncPayloadItem {
    transaction_date: string;
    ticker_symbol: string;
    transaction_type: string;
    quantity: number;
    price_per_unit: number;
    fees?: number;
    isin?: string | null;
    name?: string | null;
    portfolio_id?: string | null;
    duplicate_portfolio_ids?: string[];
}

export interface ExtensionSyncResponse {
    session_id: string;
    preview_url: string;
    staged_count: number;
    broker_name: string;
}

export interface AssetAliasCreate {
    asset_id: string;
    alias_symbol: string;
    source: string;
}

export interface ImportSessionPreview {
    valid_new: ParsedTransaction[];
    duplicates: ParsedTransaction[];
    invalid: { row_data: Record<string, unknown>; error: string }[];
    needs_mapping: ParsedTransaction[];
}

export interface ImportSessionCommit {
    transactions_to_commit: ParsedTransaction[];
    aliases_to_create: AssetAliasCreate[];
}

export interface ParsedFixedDeposit {
    bank: string;
    account_number: string;
    principal_amount: number;
    interest_rate: number;
    start_date: string;
    maturity_date: string;
    maturity_amount: number;
    interest_payout: 'Payout' | 'Cumulative';
    compounding_frequency: 'Monthly' | 'Quarterly' | 'Half-Yearly' | 'Yearly';
}

export interface FDImportPreview {
    parsed_fds: ParsedFixedDeposit[];
    duplicates: ParsedFixedDeposit[];
}

export interface FDImportCommit {
    fds_to_commit: ParsedFixedDeposit[];
}