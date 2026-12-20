import { DropdownMenu, DropdownMenuCheckboxItem, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";
import { COLUMNS } from "./columns";

export default function ColumnPicker({ hidden, onChange }: { hidden: string[]; onChange: (h: string[]) => void }) {
    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button variant="outline" size="sm">Columns</Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
                {COLUMNS.map((c) => (
                    <DropdownMenuCheckboxItem
                        key={c.id}
                        checked={!hidden.includes(c.id)}
                        onSelect={(e) => e.preventDefault()}
                        onCheckedChange={(on) => onChange(on ? hidden.filter((h) => h !== c.id) : [...hidden, c.id])}
                    >
                        {c.label}
                    </DropdownMenuCheckboxItem>
                ))}
            </DropdownMenuContent>
        </DropdownMenu>
    );
}
