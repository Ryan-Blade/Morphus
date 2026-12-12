#include <algorithm>
#include <iostream>
#include <vector>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, amount;
    if (!(cin >> n >> amount)) return 0;
    vector<int> coins(n);
    for (int &coin : coins) cin >> coin;
    vector<int> best(amount + 1, amount + 1);
    best[0] = 0;
    for (int value = 1; value <= amount; ++value) {
        for (int coin : coins) {
            if (coin <= value) best[value] = min(best[value], best[value - coin] + 1);
        }
    }
    cout << (best[amount] <= amount ? best[amount] : -1) << '\n';
}
