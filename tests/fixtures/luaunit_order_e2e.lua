local lu = require("luaunit")
TestOrder = {}
function TestOrder:test_cancel_order() lu.assertEquals(1, 1) end
function TestOrder:test_failing_order() lu.assertEquals(1, 2) end
function TestOrder:test_skipped_order() lu.skip("not yet") end
function test_create_order() lu.assertTrue(true) end
os.exit(lu.LuaUnit.run("-o", "junit", "-n", "e2e/results/luaunit"))
