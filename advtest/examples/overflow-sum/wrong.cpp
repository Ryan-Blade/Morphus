#include <iostream>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    if (!(cin >> n)) return 0;
    int sum = 0; // Incorrect: valid sums can exceed signed 32-bit range.
    for (int i = 0; i < n; ++i) {
        int value;
        cin >> value;
        sum += value;
    }
    cout << sum << '\n';
}
