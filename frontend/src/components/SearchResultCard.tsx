import type { SearchResult } from "../api/types";

interface Props {
  result: SearchResult;
}

export default function SearchResultCard({ result }: Props) {
  return (
    <div className="bg-white border border-gray-200 rounded-xl p-5 hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold text-gray-900 truncate">{result.title || "Untitled"}</h3>
          <p className="text-xs text-gray-500 mt-0.5 truncate">{result.file_path}</p>
        </div>
        <span className="inline-flex items-center rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700 whitespace-nowrap">
          {(result.score * 100).toFixed(1)}%
        </span>
      </div>

      <p className="mt-3 text-sm text-gray-600 line-clamp-3">{result.content}</p>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {result.product && (
          <span className="inline-flex items-center rounded-md bg-blue-50 px-2 py-0.5 text-xs text-blue-700">
            {result.product}
          </span>
        )}
        {result.capability && (
          <span className="inline-flex items-center rounded-md bg-green-50 px-2 py-0.5 text-xs text-green-700">
            {result.capability}
          </span>
        )}
        {result.platform && (
          <span className="inline-flex items-center rounded-md bg-amber-50 px-2 py-0.5 text-xs text-amber-700">
            {result.platform}
          </span>
        )}
        {result.content_type && (
          <span className="inline-flex items-center rounded-md bg-purple-50 px-2 py-0.5 text-xs text-purple-700">
            {result.content_type}
          </span>
        )}
      </div>
    </div>
  );
}
