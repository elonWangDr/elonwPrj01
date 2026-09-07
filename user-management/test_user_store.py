from pathlib import Path

import quickjs


def main() -> None:
    root = Path(__file__).resolve().parent
    store_js = (root / "userStore.js").read_text(encoding="utf-8")

    ctx = quickjs.Context()
    ctx.eval(store_js)
    ctx.eval(
        """
        function createMemoryStorage() {
          var data = {};
          return {
            getItem: function (key) {
              return data.hasOwnProperty(key) ? data[key] : null;
            },
            setItem: function (key, value) {
              data[key] = value;
            }
          };
        }

        var __store = new UserStore(createMemoryStorage(), 'test-users');

        function runAllTests() {
          var first = __store.addUser({ name: 'Alice', phone: '13800000000', email: 'alice@example.com' });
          if (!first.ok) { throw new Error('first add should pass'); }

          var second = __store.addUser({ name: 'Bob', phone: '13800000000', email: 'bob@example.com' });
          if (second.ok) { throw new Error('duplicate phone should fail'); }

          var third = __store.addUser({ name: 'Bob', phone: '13900000000', email: 'bob@example.com' });
          if (!third.ok) { throw new Error('third add should pass'); }

          var byName = __store.queryUsers('bob');
          if (byName.length !== 1) { throw new Error('query by name should return one'); }

          var byPhone = __store.queryUsers('1380');
          if (byPhone.length !== 1) { throw new Error('query by phone should return one'); }

          var allUsers = __store.getAllUsers();
          if (allUsers.length !== 2) { throw new Error('total users should be two'); }

          return 'PASS';
        }
        """
    )

    result = ctx.eval("runAllTests();")
    print(f"{result}: userStore.js test completed.")


if __name__ == "__main__":
    main()

