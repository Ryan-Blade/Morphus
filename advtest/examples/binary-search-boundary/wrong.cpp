#include <algorithm>
#include <iostream>
#include <vector>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, q;
    if (!(cin >> n >> q)) return 0;
    vector<int> values(n), queries(q);
    for (int &value : values) cin >> value;
    for (int &query : queries) cin >> query;
    for (int query : queries) {
        auto it = lower_bound(values.begin(), values.end(), query);
        // Incorrect: reports a one-based position while the statement asks for zero-based.
        cout << (it == values.end() ? -1 : int(it - values.begin()) + 1) << '\n';
    }
}
