local M = {}

function M.get_hello_message()
  return "Hello, World!"
end

function M.print_hello_world()
  print(M.get_hello_message())
end

M.print_hello_world()

return M
