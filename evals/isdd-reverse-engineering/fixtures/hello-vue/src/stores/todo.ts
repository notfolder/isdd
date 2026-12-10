import { reactive } from 'vue'

export interface Todo {
  id: number
  title: string
}

const state = reactive({ items: [] as Todo[], nextId: 1 })

export function useTodoStore() {
  return {
    items: state.items,
    add(title: string) {
      state.items.push({ id: state.nextId++, title })
    },
    remove(id: number) {
      const i = state.items.findIndex((t) => t.id === id)
      if (i >= 0) state.items.splice(i, 1)
    },
  }
}
