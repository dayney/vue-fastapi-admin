export interface CrudTableExpose<TRow = unknown> {
  handleSearch: () => Promise<void>
  handleReset: () => Promise<void>
  reload: () => Promise<void>
  tableData: TRow[]
}
