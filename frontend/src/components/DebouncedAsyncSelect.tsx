import {useState, useEffect, useCallback, useMemo, useRef} from "react";
import AsyncSelect from "react-select/async";
import api from "../api/axios";
import { queryClient } from "../api/queryClient";
import { useDebouncedCallback } from "../hooks/useDebounce";
import { _fkDetailCache, _fkInFlight } from "./fkDetailCache";

/**
 * Debounced AsyncSelectField Component
 *
 * A debounced version of AsyncSelectField that reduces API calls while typing.
 * Includes loading indicator during debounce period.
 *
 * @param {string} endpoint - API endpoint to fetch options (required)
 * @param {string} labelField - Field name to use as label (default: 'name')
 * @param {string} valueField - Field name to use as value (default: 'id')
 * @param {*} value - Current selected value(s)
 * @param {function} onChange - Callback function(value)
 * @param {boolean} isMulti - Enable multi-select (default: false)
 * @param {string} placeholder - Placeholder text
 * @param {boolean} isClearable - Allow clearing selection (default: true)
 * @param {boolean} isDisabled - Disable the select
 * @param {function} formatLabel - Custom function to format option label
 * @param {number} debounceDelay - Debounce delay in milliseconds (default: 300)
 * @param {string} ariaLabel - Accessible name for the input
 * @param {boolean} autoFocus - Focus the input on mount
 * @param {boolean} portalMenu - Render the menu in document.body (inside scroll containers / tables); off by default
 * @param {boolean} loadOnMount - Control whether to load options on mount (default: false)
 *
 * @example
 * <DebouncedAsyncSelect
 *   endpoint="/companies/"
 *   value={selectedCompany}
 *   onChange={setSelectedCompany}
 *   debounceDelay={500}
 *   placeholder="Search companies..."
 * />
 */
export default function DebouncedAsyncSelect({
    endpoint,
    labelField = "name",
    valueField = "id",
    value,
    onChange,
    isMulti = false,
    placeholder = "Select...",
    isClearable = true,
    isDisabled = false,
    formatLabel = null,
    className = "",
    loadOnMount = false,
    debounceDelay = 300,
    ariaLabel = undefined,
    autoFocus = false,
    portalMenu = false,
    searchCacheScope = undefined,
    searchParam = "search",
    paginateSearch = false,
    closeMenuOnSelect = true
}) {
    // Strip /api/ prefix if it exists to avoid double /api/api/
    let cleanEndpoint = endpoint?.startsWith('/api/') ? endpoint.substring(5) : endpoint;

    // Parse endpoint to separate base URL and existing query params
    const [baseEndpoint, queryString] = cleanEndpoint?.split('?') || [cleanEndpoint, ''];
    const existingParams = useMemo(() => new URLSearchParams(queryString), [queryString]);

    const [selectedOption, setSelectedOption] = useState(null);
    const [searchInput, setSearchInput] = useState("");
    const [isSearching, setIsSearching] = useState(false);
    const [failedSearch, setFailedSearch] = useState(null);
    const latestSearch = useRef(0);

    const formatOption = useCallback((item) => {
        let label;

        if (formatLabel) {
            label = formatLabel(item);
        } else {
            label = item[labelField] || item[valueField] || String(item.id);
        }

        return {
            value: item[valueField],
            label: label,
            data: item
        };
    }, [formatLabel, labelField, valueField]);

    const fetchOptionById = async (id) => {
        try {
            const numId = typeof id === 'string' ? parseInt(id, 10) : id;
            // Same URL key as AsyncSelectField so the shared cache is reused.
            const url = `${baseEndpoint}${encodeURIComponent(String(numId))}/`;
            if (_fkDetailCache.has(url)) {
                return formatOption(_fkDetailCache.get(url));
            }
            let pending = _fkInFlight.get(url);
            if (!pending) {
                pending = api.get(url).then(
                    ({data}) => {
                        _fkDetailCache.set(url, data);
                        _fkInFlight.delete(url);
                        return data;
                    },
                    (err) => {
                        _fkInFlight.delete(url);
                        throw err;
                    },
                );
                _fkInFlight.set(url, pending);
            }
            return formatOption(await pending);
        } catch (err) {
            return null;
        }
    };

    const loadSelectedOption = async (val) => {
        if (!val) {
            setSelectedOption(null);
            return;
        }

        if (typeof val === 'object' && !Array.isArray(val) && val[valueField]) {
            setSelectedOption(formatOption(val));
            return;
        }

        if (isMulti) {
            let items = Array.isArray(val) ? val : [val];

            if (items.length === 1 && typeof items[0] === 'string' && items[0].includes(',')) {
                items = items[0].split(',').map(id => id.trim()).filter(id => id);
            }

            items = items.filter(item => item !== null && item !== undefined && item !== '');

            const options = [];

            for (const item of items) {
                if (typeof item === 'object' && item[valueField]) {
                    options.push(formatOption(item));
                } else {
                    const opt = await fetchOptionById(item);
                    if (opt) options.push(opt);
                }
            }

            setSelectedOption(options);
        } else {
            const opt = await fetchOptionById(val);
            setSelectedOption(opt);
        }
    };

    // Sync internal state with external value
    useEffect(() => {
        if (value) {
            loadSelectedOption(value);
        } else {
            setSelectedOption(null);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [value]);

    // Debounced API call function
    const fetchOptionsFromAPI = useCallback(async (inputValue) => {
        const params = new URLSearchParams(existingParams);
        params.set(searchParam, inputValue.trim());
        params.set("page_size", paginateSearch ? "200" : "50");
        const options = [];
        let page = 1;
        while (true) {
            if (page > 1) params.set("page", String(page));
            const url = `${baseEndpoint}?${params.toString()}`;
            const { data } = searchCacheScope === undefined
                ? await api.get(url)
                : await queryClient.fetchQuery({
                    queryKey: ["master-option-search", searchCacheScope, url],
                    queryFn: ({ signal }) => api.get(url, { signal }),
                    staleTime: 30_000,
                    retry: false,
                });
            const results = Array.isArray(data) ? data : data?.results;
            if (!Array.isArray(results)) throw new Error("Invalid master search response");
            options.push(...results.map(formatOption));
            if (!paginateSearch || !data.next || !results.length) return options;
            page += 1;
        }
    }, [baseEndpoint, existingParams, formatOption, paginateSearch, searchCacheScope, searchParam]);

    // Create debounced version
    const debouncedFetch = useDebouncedCallback(fetchOptionsFromAPI, debounceDelay);

    // Wrapper that returns a promise for react-select
    const loadOptions = (inputValue, callback) => {
        const request = ++latestSearch.current;
        setIsSearching(true);
        setFailedSearch(null);
        debouncedFetch(inputValue)
            .then(options => callback(options))
            .catch(() => {
                if (request === latestSearch.current) setFailedSearch(inputValue);
                callback([]);
            })
            .finally(() => {
                if (request === latestSearch.current) setIsSearching(false);
            });
    };

    const handleChange = (selected) => {
        setSelectedOption(selected);
        // Prime the shared cache so the value-change lookup needs no GET.
        const picked = selected ? (Array.isArray(selected) ? selected : [selected]) : [];
        for (const opt of picked) {
            if (opt?.data?.id != null) {
                _fkDetailCache.set(`${baseEndpoint}${encodeURIComponent(String(opt.data.id))}/`, opt.data);
            }
        }

        if (isMulti) {
            const values = selected ? selected.map(opt => opt.value) : [];
            onChange(values, selected ?? []);
        } else {
            // 2nd arg (full option) is additive; existing callers ignore it.
            onChange(selected ? selected.value : null, selected ?? null);
        }
    };

    return (
        <div className="position-relative">
            <AsyncSelect
                cacheOptions={!paginateSearch}
                noOptionsMessage={({ inputValue }) => {
                    if (failedSearch === inputValue) return "Could not load options. Change the search to try again.";
                    return !inputValue && !loadOnMount ? "Type to search" : "No matching options";
                }}
                defaultOptions={loadOnMount}
                loadOptions={loadOptions}
                value={selectedOption}
                onChange={handleChange}
                isMulti={isMulti}
                closeMenuOnSelect={closeMenuOnSelect}
                blurInputOnSelect={closeMenuOnSelect ? undefined : false}
                inputValue={closeMenuOnSelect ? undefined : searchInput}
                onInputChange={closeMenuOnSelect ? undefined : (input, { action }) => {
                    const next = action === "set-value" ? "" : input; // picking an option clears the search text
                    setSearchInput(next);
                    return next;
                }}
                isClearable={isClearable}
                isDisabled={isDisabled}
                aria-label={ariaLabel}
                autoFocus={autoFocus}
                menuPortalTarget={portalMenu && typeof document !== "undefined" ? document.body : undefined}
                menuPosition={portalMenu ? "fixed" : undefined}
                placeholder={placeholder}
                className={className}
                classNamePrefix="react-select"
                styles={{
                    control: (base) => ({
                        ...base,
                        minHeight: "38px",
                        borderColor: "var(--tb-border)"
                    }),
                    menu: (base) => ({
                        ...base,
                        zIndex: 9999
                    }),
                    menuPortal: (base) => ({
                        ...base,
                        zIndex: 9999,
                        pointerEvents: "auto" // a Radix Dialog sets pointer-events:none on <body>; the portalled menu must stay clickable
                    })
                }}
            />

            {/* Searching indicator */}
            {isSearching && (
                <div
                    className="position-absolute end-0 top-50 translate-middle-y"
                    style={{ pointerEvents: 'none', marginRight: '40px', zIndex: 10000 }}
                >
                    <span className="inline-block size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent text-primary" aria-hidden="true" />
                </div>
            )}
        </div>
    );
}
