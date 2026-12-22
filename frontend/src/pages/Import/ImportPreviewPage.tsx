import React, { useEffect, useState, useMemo } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useImportSession, useImportSessionPreview, useCommitImportSession } from '../../hooks/useImport';
import { usePortfolios } from '../../hooks/usePortfolios';
import { formatCurrency, formatDate } from '../../utils/formatting';
import { ParsedTransaction, AssetAliasCreate } from '../../types/import';
import AssetAliasMappingModal from '../../components/modals/AssetAliasMappingModal';
import ImportTransactionCard from '../../components/Import/ImportTransactionCard';

const ImportPreviewPage: React.FC = () => {
    const { sessionId } = useParams<{ sessionId: string }>();
    const navigate = useNavigate();

    // State for managing which transactions are selected for commit
    const [selectedTransactionIndices, setSelectedTransactionIndices] = useState<Set<number>>(new Set());
    const [aliasesToCreate, setAliasesToCreate] = useState<AssetAliasCreate[]>([]);
    const [isAliasModalOpen, setAliasModalOpen] = useState(false);
    const [tickerToMap, setTickerToMap] = useState<string | null>(null);
    const [rowPortfolioOverrides, setRowPortfolioOverrides] = useState<Record<number, string>>({});
    const [bulkPortfolioId, setBulkPortfolioId] = useState<string>('');

    const { data: portfolios = [] } = usePortfolios();


    const { data: session, isLoading: isLoadingSession, error: sessionError } = useImportSession(sessionId!);
    const { data: previewData, isLoading: isLoadingPreview, error: previewError } = useImportSessionPreview(sessionId!, aliasesToCreate);
    const commitMutation = useCommitImportSession();

    const allSelectableRows = useMemo(() => {
        if (!previewData) return [];
        return [
            ...previewData.valid_new.map((tx, idx) => ({
                tx,
                initialDuplicate: false,
                rowId: idx,
            })),
            ...previewData.duplicates.map((tx, idx) => ({
                tx,
                initialDuplicate: true,
                rowId: previewData.valid_new.length + idx,
            })),
        ];
    }, [previewData]);

    const isRowDuplicateForPortfolio = (
        row: { tx: ParsedTransaction; initialDuplicate: boolean },
        targetPortfolioId: string
    ) => {
        if (Array.isArray(row.tx.duplicate_portfolio_ids)) {
            return row.tx.duplicate_portfolio_ids.includes(targetPortfolioId);
        }
        return row.initialDuplicate;
    };

    const { dynamicNewRows, dynamicDuplicateRows } = useMemo(() => {
        const defaultPid = session?.portfolio_id || '';
        const newRows: typeof allSelectableRows = [];
        const dupRows: typeof allSelectableRows = [];
        for (const row of allSelectableRows) {
            const targetPid = rowPortfolioOverrides[row.rowId] || row.tx.portfolio_id || defaultPid;
            if (isRowDuplicateForPortfolio(row, targetPid)) {
                dupRows.push(row);
            } else {
                newRows.push(row);
            }
        }
        return { dynamicNewRows: newRows, dynamicDuplicateRows: dupRows };
    }, [allSelectableRows, rowPortfolioOverrides, session?.portfolio_id]);

    // When data loads, pre-select all valid new transactions
    useEffect(() => {
        if (previewData?.valid_new) {
            // Performance: Using .keys() to create a Set of indices avoids intermediate array creation overhead
            const initialSelection = new Set(previewData.valid_new.keys());
            setSelectedTransactionIndices(initialSelection);
        }
    }, [previewData?.valid_new]);

    useEffect(() => {
        if (session && allSelectableRows.length > 0) {
            const initialMap: Record<number, string> = {};
            allSelectableRows.forEach(({ tx, rowId }) => {
                initialMap[rowId] = tx.portfolio_id || session.portfolio_id;
            });
            setRowPortfolioOverrides(initialMap);
            setBulkPortfolioId(session.portfolio_id);
        }
    }, [allSelectableRows, session]);

    const hasCommittedTransactions =
        commitMutation.data?.msg.startsWith("Successfully committed") &&
        !commitMutation.data?.msg.includes(" 0 transactions");

    useEffect(() => {
        if (commitMutation.isSuccess && session && hasCommittedTransactions) {
            setTimeout(() => {
                navigate(`/portfolios/${session.portfolio_id}`);
            }, 2000);
        }
    }, [commitMutation.isSuccess, hasCommittedTransactions, session, navigate]);

    if (!sessionId) return <div className="alert alert-error">No session ID provided.</div>;
    if (isLoadingSession || isLoadingPreview) return <div>Loading import preview...</div>;
    if (sessionError || previewError) return <div className="alert alert-error">Error loading import data: {sessionError?.message || previewError?.message}</div>;
    if (!session || !previewData) return <div className="alert">No data available for this import session.</div>;

    const handleToggleSelection = (transactionIndex: number) => {
        setSelectedTransactionIndices(prevSelection => {
            const newSelection = new Set(prevSelection);
            if (newSelection.has(transactionIndex)) {
                newSelection.delete(transactionIndex);
            } else {
                newSelection.add(transactionIndex);
            }
            return newSelection;
        });
    };

    const handleToggleSelectAll = () => {
        if (selectedTransactionIndices.size === allSelectableRows.length) {
            setSelectedTransactionIndices(new Set()); // Deselect all
        } else {
            const allIndices = new Set(allSelectableRows.map((r) => r.rowId));
            setSelectedTransactionIndices(allIndices); // Select all
        }
    };

    const handleOpenAliasModal = (ticker: string) => {
        setTickerToMap(ticker);
        setAliasModalOpen(true);
    };

    const handleCloseAliasModal = () => {
        setTickerToMap(null);
        setAliasModalOpen(false);
    };

    const handleAliasCreated = (alias: AssetAliasCreate) => {
        // Update the list of pending aliases. React Query will automatically refetch the preview
        // because `aliasesToCreate` is now part of the query key for `useImportSessionPreview`.
        setAliasesToCreate(prev => [...prev.filter(a => a.alias_symbol !== alias.alias_symbol), alias]);
    };

    const handleChangeRowPortfolio = (rowId: number, nextPortfolioId: string) => {
        const row = allSelectableRows.find((r) => r.rowId === rowId);
        if (row) {
            const prevPid = rowPortfolioOverrides[rowId] || row.tx.portfolio_id || session.portfolio_id;
            const wasDup = isRowDuplicateForPortfolio(row, prevPid);
            const nowDup = isRowDuplicateForPortfolio(row, nextPortfolioId);
            if (wasDup && !nowDup) {
                setSelectedTransactionIndices((prev) => new Set([...prev, rowId]));
            } else if (!wasDup && nowDup) {
                setSelectedTransactionIndices((prev) => {
                    const next = new Set(prev);
                    next.delete(rowId);
                    return next;
                });
            }
        }
        setRowPortfolioOverrides((prev) => ({
            ...prev,
            [rowId]: nextPortfolioId,
        }));
    };

    const handleCommit = () => {
        if (sessionId && session.portfolio_id) {
            const transactions_to_commit = allSelectableRows
                .filter(({ rowId }) => selectedTransactionIndices.has(rowId))
                .map(({ tx, rowId }) => {
                    const targetPid = rowPortfolioOverrides[rowId] || tx.portfolio_id || session.portfolio_id;
                    return targetPid && targetPid !== session.portfolio_id
                        ? { ...tx, portfolio_id: targetPid }
                        : tx;
                });
            commitMutation.mutate({
                sessionId,
                portfolioId: session.portfolio_id,
                commitPayload: {
                    transactions_to_commit,
                    aliases_to_create: aliasesToCreate,
                },
            });
        }
    };

    const handleBulkAssignPortfolio = () => {
        if (!bulkPortfolioId) return;
        const newlyNonDup: number[] = [];
        const newlyDup: number[] = [];
        selectedTransactionIndices.forEach((rowId) => {
            const row = allSelectableRows.find((r) => r.rowId === rowId);
            if (!row) return;
            const prevPid = rowPortfolioOverrides[rowId] || row.tx.portfolio_id || session.portfolio_id;
            const wasDup = isRowDuplicateForPortfolio(row, prevPid);
            const nowDup = isRowDuplicateForPortfolio(row, bulkPortfolioId);
            if (wasDup && !nowDup) newlyNonDup.push(rowId);
            if (!wasDup && nowDup) newlyDup.push(rowId);
        });
        setRowPortfolioOverrides((prev) => {
            const next = { ...prev };
            selectedTransactionIndices.forEach((idx) => {
                next[idx] = bulkPortfolioId;
            });
            return next;
        });
        if (newlyNonDup.length > 0 || newlyDup.length > 0) {
            setSelectedTransactionIndices((prev) => {
                const next = new Set(prev);
                newlyNonDup.forEach((id) => next.add(id));
                newlyDup.forEach((id) => next.delete(id));
                return next;
            });
        }
    };

    const handleCancel = () => navigate('/import');

    const renderStatusBadge = (status: string) => {
        const baseClasses = 'badge';
        switch (status) {
            case 'PARSED': return `${baseClasses} badge-info`;
            case 'COMPLETED': return `${baseClasses} badge-success`;
            case 'FAILED': return `${baseClasses} badge-error`;
            default: return `${baseClasses} badge-ghost`;
        }
    };

    const canCommit = session.status === 'PARSED' && selectedTransactionIndices.size > 0;

    const TransactionTable = ({ rows, selectable = false, isDuplicate = false }: { rows: typeof allSelectableRows, selectable?: boolean, isDuplicate?: boolean }) => (
        <>
            {/* Desktop Table View */}
            <div className="hidden lg:block overflow-x-auto">
                <table className="table-auto w-full">
                    <thead className="bg-gray-50 dark:bg-gray-700">
                        <tr>
                            {selectable && (
                                <th className="p-3 w-12"><input type="checkbox" className="checkbox" checked={selectedTransactionIndices.size === allSelectableRows.length && allSelectableRows.length > 0} onChange={handleToggleSelectAll} /></th>
                            )}
                            <th className="p-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">Status</th>
                            <th className="p-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">Date</th>
                            <th className="p-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">Ticker</th>
                            <th className="p-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">Type</th>
                            <th className="p-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Quantity</th>
                            <th className="p-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Price/Unit</th>
                            <th className="p-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Fees</th>
                            {selectable && portfolios.length > 1 && (
                                <th className="p-3 text-left text-xs font-medium text-gray-500 dark:text-gray-300 uppercase tracking-wider">Target Portfolio</th>
                            )}
                        </tr>
                    </thead>
                    <tbody className="bg-white dark:bg-gray-800 divide-y divide-gray-200 dark:divide-gray-600 text-gray-900 dark:text-gray-200">
                        {rows.map(({ tx, rowId }) => {
                            return (
                                <tr key={rowId} className="hover:bg-gray-50 dark:hover:bg-gray-700">
                                    {selectable && (
                                        <td className="p-3"><input type="checkbox" className="checkbox" checked={selectedTransactionIndices.has(rowId)} onChange={() => handleToggleSelection(rowId)} /></td>
                                    )}
                                    <td className="p-3 whitespace-nowrap">{isDuplicate ? <span className="badge badge-warning">Duplicate</span> : <span className="badge badge-success">New</span>}</td>
                                    <td className="p-3 whitespace-nowrap">{formatDate(tx.transaction_date)}</td>
                                    <td className="p-3 whitespace-nowrap font-medium">
                                        <div>{tx.ticker_symbol}</div>
                                        {tx.name && tx.name !== tx.ticker_symbol && (
                                            <div className="text-xs font-normal text-gray-500 dark:text-gray-400 max-w-[260px] truncate" title={tx.name}>
                                                {tx.name}
                                            </div>
                                        )}
                                    </td>
                                    <td className="p-3 whitespace-nowrap"><span className={`badge ${tx.transaction_type.toUpperCase() === 'BUY' ? 'badge-success' : 'badge-error'}`}>{tx.transaction_type.toUpperCase()}</span></td>
                                    <td className="p-3 whitespace-nowrap text-right">{tx.quantity}</td>
                                    <td className="p-3 whitespace-nowrap text-right">{formatCurrency(tx.price_per_unit)}</td>
                                    <td className="p-3 whitespace-nowrap text-right">{formatCurrency(tx.fees)}</td>
                                    {selectable && portfolios.length > 1 && (
                                        <td className="p-3 whitespace-nowrap">
                                            <select
                                                value={rowPortfolioOverrides[rowId] || session.portfolio_id}
                                                onChange={(e) => handleChangeRowPortfolio(rowId, e.target.value)}
                                                className="select select-xs select-bordered max-w-[160px]"
                                            >
                                                {portfolios.map((pf) => (
                                                    <option key={pf.id} value={pf.id}>
                                                        {pf.name}
                                                    </option>
                                                ))}
                                            </select>
                                        </td>
                                    )}
                                </tr>
                            )
                        })}
                    </tbody>
                </table>
            </div>

            {/* Mobile Card View */}
            <div className="lg:hidden space-y-1">
                {selectable && rows.length > 0 && (
                    <div className="flex justify-between items-center mb-3 px-1">
                        <label className="flex items-center gap-2 text-sm font-medium text-gray-600 dark:text-gray-400">
                            <input
                                type="checkbox"
                                className="checkbox checkbox-sm"
                                checked={selectedTransactionIndices.size === allSelectableRows.length && allSelectableRows.length > 0}
                                onChange={handleToggleSelectAll}
                            />
                            Select All
                        </label>
                    </div>
                )}
                {rows.map(({ tx, rowId }) => {
                    return (
                        <ImportTransactionCard
                            key={rowId}
                            transaction={tx}
                            isSelected={selectedTransactionIndices.has(rowId)}
                            onToggleSelection={() => handleToggleSelection(rowId)}
                            isDuplicate={isDuplicate}
                            isNeedsMapping={false}
                            portfolios={portfolios}
                            selectedPortfolioId={rowPortfolioOverrides[rowId] || session.portfolio_id}
                            onChangePortfolio={(pid) => handleChangeRowPortfolio(rowId, pid)}
                        />
                    );
                })}
            </div>
        </>
    );

    const NeedsMappingTable = ({ transactions, onMapTicker }: { transactions: ParsedTransaction[], onMapTicker: (ticker: string) => void }) => (
        <>
            {/* Desktop Table View */}
            <div className="hidden lg:block overflow-x-auto">
                <table className="table-auto w-full">
                    <thead className="bg-gray-50">
                        <tr>
                            <th className="p-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Date</th>
                            <th className="p-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Ticker</th>
                            <th className="p-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Type</th>
                            <th className="p-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Quantity</th>
                            <th className="p-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Price/Unit</th>
                            <th className="p-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="bg-white dark:bg-gray-800 divide-y divide-gray-200 dark:divide-gray-600 text-gray-900 dark:text-gray-200">
                        {transactions.map((tx, index) => (
                            <tr key={index} className="hover:bg-gray-50 dark:hover:bg-gray-700">
                                <td className="p-3 whitespace-nowrap">{formatDate(tx.transaction_date)}</td>
                                <td className="p-3 font-medium max-w-xs break-words">{tx.ticker_symbol}</td>
                                <td className="p-3 whitespace-nowrap"><span className={`badge ${tx.transaction_type.toUpperCase() === 'BUY' ? 'badge-success' : 'badge-error'}`}>{tx.transaction_type.toUpperCase()}</span></td>
                                <td className="p-3 whitespace-nowrap text-right">{tx.quantity}</td>
                                <td className="p-3 whitespace-nowrap text-right">{formatCurrency(tx.price_per_unit)}</td>
                                <td className="p-3 whitespace-nowrap text-right">
                                    <button
                                        className="btn btn-xs btn-outline btn-primary"
                                        onClick={() => onMapTicker(tx.ticker_symbol)}
                                    >
                                        Map Symbol
                                    </button>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {/* Mobile Card View */}
            <div className="lg:hidden space-y-1">
                {transactions.map((tx, index) => (
                    <ImportTransactionCard
                        key={index}
                        transaction={tx}
                        isSelected={true}
                        onToggleSelection={() => { }}
                        isDuplicate={false}
                        isNeedsMapping={true}
                        onMapTicker={() => onMapTicker(tx.ticker_symbol)}
                    />
                ))}
            </div>
        </>
    );

    const InvalidTransactionTable = ({ invalidRows }: { invalidRows: { row_data: Record<string, unknown>; error: string }[] }) => {
        return (
            <>
                {/* Desktop Table View */}
                <div className="hidden lg:block overflow-x-auto">
                    <table className="table-auto w-full">
                        <thead className="bg-gray-50">
                            <tr>
                                <th className="p-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Original Data</th>
                                <th className="p-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">Error</th>
                            </tr>
                        </thead>
                        <tbody className="bg-white dark:bg-gray-800 divide-y divide-gray-200 dark:divide-gray-600 text-gray-900 dark:text-gray-200">
                            {invalidRows.map((item, index) => (
                                <tr key={index} className="hover:bg-gray-50 dark:hover:bg-gray-700">
                                    <td className="p-3 text-xs text-gray-500 break-all">{JSON.stringify(item.row_data)}</td>
                                    <td className="p-3 whitespace-nowrap"><span className="badge badge-error">{item.error}</span></td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>

                {/* Mobile Card View */}
                <div className="lg:hidden space-y-3">
                    {invalidRows.map((item, index) => (
                        <div key={index} className="card p-4 border-l-4 border-l-error bg-red-50 dark:bg-red-900/10">
                            <div className="flex justify-between items-start mb-2">
                                <span className="badge badge-error badge-xs">Invalid</span>
                                <span className="text-[10px] font-bold text-red-600 dark:text-red-400 uppercase">Error</span>
                            </div>
                            <p className="text-xs font-semibold text-red-700 dark:text-red-300 mb-2">{item.error}</p>
                            <div className="mt-2 pt-2 border-t border-red-100 dark:border-red-800">
                                <span className="text-[10px] text-gray-500 uppercase font-bold block mb-1">Row Data</span>
                                <code className="text-[10px] block bg-white dark:bg-gray-900 p-2 rounded break-all whitespace-pre-wrap text-gray-700 dark:text-gray-300 border border-red-50 dark:border-red-900/50">
                                    {JSON.stringify(item.row_data, null, 2)}
                                </code>
                            </div>
                        </div>
                    ))}
                </div>
            </>
        );
    };

    return (
        <div>
            <div className="flex justify-between items-center mb-4">
                <h1 className="text-3xl font-bold text-gray-800 dark:text-gray-100">Import Preview</h1>
                <span className={renderStatusBadge(session.status)}>{session.status}</span>
            </div>
            <p className="text-gray-600 dark:text-gray-400 mb-4">Review the transactions parsed from <span className="font-semibold">{session.file_name}</span> for portfolio <span className="font-semibold">{session.portfolio.name}</span>.</p>

            {/* Warning about cross-verification */}
            <div className="alert alert-warning mb-8">
                <svg xmlns="http://www.w3.org/2000/svg" className="stroke-current shrink-0 h-6 w-6" fill="none" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" /></svg>
                <div>
                    <span className="font-bold">Important:</span> Please cross-verify all imported transactions against your original statements.
                    Some transactions may not be extractable due to PDF formatting issues.
                    If any transactions are missing, please add them manually after import.
                </div>
            </div>

            <div className="space-y-6">
                {/* New Transactions */}
                <div className="card p-4 sm:p-6 overflow-hidden">
                    <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                        <h2 className="text-xl font-medium">
                            New Transactions ({dynamicNewRows.length})
                        </h2>
                        {portfolios.length > 1 && allSelectableRows.length > 0 && (
                            <div className="flex flex-wrap items-center gap-2 text-xs">
                                <span className="text-gray-500 dark:text-gray-400">Bulk Assign Selected:</span>
                                <select
                                    value={bulkPortfolioId}
                                    onChange={(e) => setBulkPortfolioId(e.target.value)}
                                    className="select select-xs select-bordered"
                                >
                                    {portfolios.map((pf) => (
                                        <option key={pf.id} value={pf.id}>
                                            {pf.name}
                                        </option>
                                    ))}
                                </select>
                                <button
                                    type="button"
                                    onClick={handleBulkAssignPortfolio}
                                    disabled={selectedTransactionIndices.size === 0}
                                    className="btn btn-xs btn-outline"
                                >
                                    Apply ({selectedTransactionIndices.size})
                                </button>
                            </div>
                        )}
                    </div>
                    {dynamicNewRows.length > 0 ? <TransactionTable rows={dynamicNewRows} selectable={true} /> : <p className="text-center text-gray-500 py-4">No new transactions to import.</p>}
                </div>

                {/* Duplicate Transactions */}
                {dynamicDuplicateRows.length > 0 && (
                    <div className="card p-4 sm:p-6 overflow-hidden">
                        <h2 className="text-xl font-medium mb-4">
                            Potential Duplicates ({dynamicDuplicateRows.length})
                        </h2>
                        <p className="text-sm text-gray-500 mb-4">These transactions seem to already exist in the selected target portfolio. Select them if you want to import them anyway, or choose a different target portfolio.</p>
                        <TransactionTable rows={dynamicDuplicateRows} selectable={true} isDuplicate={true} />
                    </div>
                )}

                {/* Transactions Needing Mapping */}
                {previewData.needs_mapping.length > 0 && (
                    <div className="card p-4 sm:p-6 bg-blue-50 dark:bg-blue-900/30 border-blue-200 dark:border-blue-700 overflow-hidden">
                        <h2 className="text-xl font-medium mb-4 text-blue-800 dark:text-blue-300">
                            Transactions Needing Mapping ({previewData.needs_mapping.length})
                        </h2>
                        <p className="text-sm text-blue-700 dark:text-blue-400 mb-4">
                            These transactions have unrecognized ticker symbols. Map them to an existing asset to include them in the import.
                        </p>
                        <NeedsMappingTable transactions={previewData.needs_mapping} onMapTicker={handleOpenAliasModal} />
                    </div>
                )}

                {/* Invalid Transactions */}
                {previewData.invalid.length > 0 && (
                    <div className="card p-4 sm:p-6 bg-red-50 dark:bg-red-900/30 border-red-200 dark:border-red-700 overflow-hidden">
                        <h2 className="text-xl font-medium mb-4 text-red-800 dark:text-red-300">
                            Invalid Transactions ({previewData.invalid.length})
                        </h2>
                        <p className="text-sm text-red-700 dark:text-red-400 mb-4">
                            These rows from the file could not be parsed and will be ignored. This is usually due to missing or malformed data.
                        </p>
                        <InvalidTransactionTable invalidRows={previewData.invalid} />
                    </div>
                )}
            </div>

            <div className="mt-8 flex justify-end gap-4">
                <button onClick={handleCancel} className="btn btn-secondary" disabled={commitMutation.isPending || commitMutation.isSuccess}>Cancel</button>
                <button onClick={handleCommit} className="btn btn-primary" disabled={!canCommit || commitMutation.isPending || commitMutation.isSuccess}>
                    {commitMutation.isPending ? 'Committing...' : `Commit ${selectedTransactionIndices.size} Transactions`}
                </button>
            </div>

            {commitMutation.isSuccess && (
                <div className={`alert ${hasCommittedTransactions ? 'alert-success' : 'alert-warning'} mt-4`}>
                    {commitMutation.data?.msg}
                    {hasCommittedTransactions && " Redirecting to portfolio..."}
                </div>
            )}
            {commitMutation.isError && (
                <div className="alert alert-error mt-4">
                    Error committing transactions: {((commitMutation.error as { response?: { data?: { detail?: string } } }).response?.data?.detail) || (commitMutation.error as Error).message}
                </div>
            )}

            {session && tickerToMap && (
                <AssetAliasMappingModal
                    isOpen={isAliasModalOpen}
                    onClose={handleCloseAliasModal}
                    unrecognizedTicker={tickerToMap}
                    portfolioId={session.portfolio_id}
                    source={session.source}
                    onAliasCreated={handleAliasCreated}
                />
            )}
        </div>
    );
};

export default ImportPreviewPage;