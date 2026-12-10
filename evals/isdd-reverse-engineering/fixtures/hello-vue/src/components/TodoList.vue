<script setup lang="ts">
import { ref } from 'vue'
import { useTodoStore } from '../stores/todo'

const store = useTodoStore()
const title = ref('')

function addTodo() {
  const text = title.value.trim()
  if (!text) return
  store.add(text)
  title.value = ''
}

function removeTodo(id: number) {
  store.remove(id)
}
</script>

<template>
  <form @submit.prevent="addTodo">
    <input v-model="title" placeholder="やることを入力" />
    <button type="submit">追加</button>
  </form>
  <ul>
    <li v-for="item in store.items" :key="item.id">
      {{ item.title }}
      <button @click="removeTodo(item.id)">削除</button>
    </li>
  </ul>
</template>

<style scoped>
form { display: flex; gap: 0.5rem; }
</style>
