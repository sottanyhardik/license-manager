import { selectAriaLabel } from "./selectA11y";
import {useState, useEffect, useCallback, useMemo} from "react";
import { selectTheme, skin } from "@/components/reactSelectSkin";
import AsyncSelect from "react-select/async";
import { components as rsComponents, type ValueContainerProps } from "react-select";
import api from "../api/axios";
import { _fkDetailCache, _fkInFlight } from "./fkDetailCache";
import { useDebouncedCallback } from "../hooks/useDebounce";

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
/** Multi-select value container that shows at most `maxVisibleChips` chips plus "+N", so the control keeps one row
 *  whatever the selection (and whether or not the labels have resolved yet) instead of reflowing the page (CLS). */
function CompactValueContainer({ children, ...props }: ValueContainerProps) {
    const max = (props.selectProps as { maxVisibleChips?: number }).maxVisibleChips ?? Infinity;
    const [chips, input] = Array.isArray(children) ? children : [children, null];
    const list = Array.isArray(chips) ? chips : [];
    const extra = Math.max(0, list.length - max);
    return (
        <rsComponents.ValueContainer {...props}>
            {extra > 0 ? list.slice(0, max) : chips}
            {extra > 0 && <span className="shrink-0 px-1 text-xs text-muted-foreground" title={`${list.length} selected`}>+{extra} more</span>}
            {input}
        </rsComponents.ValueContainer>
    );
}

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
    inputId = undefined,
    maxVisibleChips = undefined,
}) {
    // Strip /api/ prefix if it exists to avoid double /api/api/
    let cleanEndpoint = endpoint?.startsWith('/api/') ? endpoint.substring(5) : endpoint;

    // Parse endpoint to separate base URL and existing query params
    const [baseEndpoint, queryString] = cleanEndpoint?.split('?') || [cleanEndpoint, ''];
    const existingParams = useMemo(() => new URLSearchParams(queryString), [queryString]);

    const [selectedOption, setSelectedOption] = useState(null);
    const [isSearching, setIsSearching] = useState(false);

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
            const url = `${baseEndpoint}${numId}/`;
            // Shared with AsyncSelectField: dedupes remounts and concurrent lookups.
            if (!_fkDetailCache.has(url)) {
                let pending = _fkInFlight.get(url);
                if (!pending) {
                    pending = api.get(url).then(({data}) => { _fkDetailCache.set(url, data); return data; })
                        .finally(() => _fkInFlight.delete(url));
                    _fkInFlight.set(url, pending);
                }
                await pending;
            }
            return formatOption(_fkDetailCache.get(url));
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

            // Batch the uncached numeric ids into one list call (?id=1,2,3) and seed the
            // shared cache; anything the endpoint doesn't return falls back to per-id GET.
            const missing = items.filter(i => typeof i !== 'object' && /^\d+$/.test(String(i).trim())
                && !_fkDetailCache.has(`${baseEndpoint}${parseInt(String(i), 10)}/`));
            if (missing.length > 1) {
                try {
                    const {data} = await api.get(baseEndpoint, {params: {id: missing.join(','), page_size: missing.length}});
                    for (const row of data.results || data || []) {
                        if (row?.id != null) _fkDetailCache.set(`${baseEndpoint}${row.id}/`, row);
                    }
                } catch { /* per-id fallback below */ }
            }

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
        try {
            const params = new URLSearchParams(existingParams);
            params.set('search', inputValue);
            params.set('page_size', '50');

            const {data} = await api.get(`${baseEndpoint}?${params.toString()}`);

            const results = data.results || data || [];
            return results.map(item => formatOption(item));
        } catch (err) {
            return [];
        } finally {
            setIsSearching(false);
        }
    }, [baseEndpoint, existingParams, formatOption]);

    // Create debounced version
    const debouncedFetch = useDebouncedCallback(fetchOptionsFromAPI, debounceDelay);

    // Wrapper that returns a promise for react-select
    const loadOptions = (inputValue, callback) => {
        setIsSearching(true);

        // Call the debounced function and handle the result
        debouncedFetch(inputValue)
            .then(options => { if (callback) callback(options); })
            .catch(() => { if (callback) callback([]); });
    };

    const handleChange = (selected) => {
        setSelectedOption(selected);

        if (isMulti) {
            const values = selected ? selected.map(opt => opt.value) : [];
            onChange(values);
        } else {
            onChange(selected ? selected.value : null);
        }
    };

    return (
        <div className="position-relative">
            <AsyncSelect
                cacheOptions
                defaultOptions={loadOnMount}
                loadOptions={loadOptions}
                value={selectedOption}
                onChange={handleChange}
                isMulti={isMulti}
                isClearable={isClearable}
                isDisabled={isDisabled}
                placeholder={placeholder}
                aria-label={selectAriaLabel(ariaLabel, placeholder)}
                inputId={inputId}
                className={className}
                classNamePrefix="react-select"
                {...(maxVisibleChips ? { components: { ValueContainer: CompactValueContainer }, maxVisibleChips } : {})}
                theme={selectTheme} styles={skin({
                    ...(maxVisibleChips ? {
                        valueContainer: (base) => ({ ...base, flexWrap: "nowrap", overflow: "hidden" }),
                        multiValue: (base) => ({ ...base, minWidth: 0, maxWidth: "80%" }),
                    } : {}),
                    control: (base) => ({
                        ...base,
                        minHeight: "38px",
                        
                    }),
                    menu: (base) => ({
                        ...base,
                        zIndex: 9999
                    })
                })}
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
