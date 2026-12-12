import React, { useState } from 'react';
import { MarketNewsArticle } from '../../types/marketNews';
import { ConcallAnalysisModal } from '../Dashboard/ConcallAnalysisModal';

interface AssetNewsSectionProps {
  articles: MarketNewsArticle[];
}

const SentimentBadge: React.FC<{ sentiment: string }> = ({ sentiment }) => {
  switch (sentiment) {
    case 'POSITIVE':
      return (
        <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/60">
          Bullish
        </span>
      );
    case 'NEGATIVE':
      return (
        <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300 border border-rose-200 dark:border-rose-800/60">
          Bearish
        </span>
      );
    default:
      return (
        <span className="px-2 py-0.5 text-xs font-medium rounded-full bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300 border border-gray-200 dark:border-gray-700">
          Neutral
        </span>
      );
  }
};

export const AssetNewsSection: React.FC<AssetNewsSectionProps> = ({ articles }) => {
  const [selectedConcall, setSelectedConcall] = useState<MarketNewsArticle | null>(null);

  const bullishCount = articles.filter((a) => a.sentiment === 'POSITIVE').length;
  const bearishCount = articles.filter((a) => a.sentiment === 'NEGATIVE').length;
  const neutralCount = articles.length - bullishCount - bearishCount;

  return (
    <div className="card dark:bg-gray-800 dark:border-gray-700 p-4 sm:p-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <h2 className="text-base sm:text-lg font-semibold text-gray-900 dark:text-gray-100">
          Recent News, Filings & Concalls
        </h2>
        {articles.length > 0 && (
          <div className="flex items-center gap-2 text-xs">
            <span className="text-emerald-600 dark:text-emerald-400 font-medium">
              {bullishCount} Bullish
            </span>
            <span className="text-gray-400">•</span>
            <span className="text-gray-600 dark:text-gray-400">
              {neutralCount} Neutral
            </span>
            <span className="text-gray-400">•</span>
            <span className="text-rose-600 dark:text-rose-400 font-medium">
              {bearishCount} Bearish
            </span>
          </div>
        )}
      </div>

      {articles.length === 0 ? (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          No recent news or exchange filings found for this asset.
        </p>
      ) : (
        <div className="space-y-3">
          {articles.map((article) => (
            <div
              key={article.id}
              className="p-3 rounded-lg border border-gray-100 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-900/30 space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
                  <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300 font-medium">
                    {article.category}
                  </span>
                  <span>{article.source}</span>
                  <span>•</span>
                  <span>{new Date(article.published_at).toLocaleDateString()}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <SentimentBadge sentiment={article.sentiment} />
                  {article.category === 'BROKER_REPORT' && article.metadata_json?.target_price && (
                    <span className="px-2 py-0.5 text-xs font-mono font-bold rounded bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300 border border-amber-200 dark:border-amber-800/60">
                      Target: ₹{Number(article.metadata_json.target_price).toFixed(2)}
                    </span>
                  )}
                </div>
              </div>

              <a
                href={article.url}
                target="_blank"
                rel="noopener noreferrer"
                className="block text-sm font-medium text-gray-900 dark:text-gray-100 hover:text-blue-600 dark:hover:text-blue-400"
              >
                {article.title}
              </a>

              {article.summary && (
                <p className="text-xs text-gray-600 dark:text-gray-400 line-clamp-2">
                  {article.summary}
                </p>
              )}

              {article.category === 'CONCALL' && (
                <button
                  type="button"
                  onClick={() => setSelectedConcall(article)}
                  className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  Open Concall Intelligence →
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {selectedConcall && (
        <ConcallAnalysisModal
          isOpen={Boolean(selectedConcall)}
          article={selectedConcall}
          onClose={() => setSelectedConcall(null)}
        />
      )}
    </div>
  );
};
