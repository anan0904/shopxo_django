const store = require('../../utils/store');
const api = require('../../utils/api');

const STATUS_LABEL = {
  pending_pay: '待付款',
  pending_service: '待服务',
  pending_send: '待发货',
  pending_receive: '待收货',
  pending_comment: '待评价',
  refund: '退款/售后',
  completed: '已完成',
  cancelled: '已取消'
};

Page({
  data: {
    tabs: [
      { key: 'all', label: '全部' },
      { key: 'pending_pay', label: '待付款' },
      { key: 'pending_send', label: '待发货' },
      { key: 'pending_receive', label: '待收货' },
      { key: 'pending_comment', label: '待评价' },
      { key: 'refund', label: '退款/售后' }
    ],
    activeTab: 'all',
    orders: [],
    empty: true,
    shopTel: '',
    aftersaleDays: 0
  },

  onLoad(options) {
    if (options.status) {
      const valid = this.data.tabs.some(function (t) { return t.key === options.status; });
      if (valid) this.setData({ activeTab: options.status });
    }
    // 站点设置落地：客服电话/售后时限来自后台「站点设置」
    store.meta().then((res) => {
      this.setData({ shopTel: res.shopTel || '', aftersaleDays: res.aftersaleDays || 0 });
    }).catch(function () {});
  },

  onShow() {
    this.load();
  },

  /** 状态筛选交给后端（待发货 tab 会同时包含待服务的预约单） */
  load() {
    store.orders(this.data.activeTab).then((res) => {
      const orders = (res.list || []).map((o) => this.buildOrder(o));
      this.setData({ orders: orders, empty: orders.length === 0 });
    }).catch(api.toast);
  },

  buildOrder(o) {
    const actions = [];
    if (o.status === 'pending_pay') {
      actions.push({ key: 'cancel', label: '取消订单', primary: false });
      actions.push({ key: 'pay', label: '去支付', primary: true });
    } else if (o.status === 'pending_send') {
      actions.push({ key: 'remind', label: '提醒发货', primary: false });
    } else if (o.status === 'pending_service') {
      actions.push({ key: 'contact', label: '联系服务', primary: false });
      actions.push({ key: 'finish', label: '确认完成', primary: true });
    } else if (o.status === 'pending_receive') {
      actions.push({ key: 'refund', label: '申请售后', primary: false });
      actions.push({ key: 'receive', label: '确认收货', primary: true });
    } else if (o.status === 'pending_comment') {
      actions.push({ key: 'comment', label: '去评价', primary: true });
    } else if (o.status === 'completed') {
      actions.push({ key: 'again', label: '再来一单', primary: true });
    } else if (o.status === 'cancelled') {
      actions.push({ key: 'again', label: '重新下单', primary: false });
    }
    // 服务人员位置已上报（打卡/上报触发）：客户可打开地图查看服务人员位置
    if (o.staffLocTime) {
      actions.push({ key: 'staffLoc', label: '查看服务人员位置', primary: false });
    }
    // 后台售后管理：最新工单状态/退款方式/拒绝原因拼成展示文案
    let aftersaleText = '';
    if (o.aftersale) {
      const a = o.aftersale;
      aftersaleText = a.statusText
        + (a.refuseReason ? '（拒绝原因：' + a.refuseReason + '）' : '')
        + (a.refundmentText ? ' · ' + a.refundmentText : '');
    }
    return Object.assign({}, o, { statusText: STATUS_LABEL[o.status] || o.status, aftersaleText: aftersaleText, actions: actions });
  },

  switchTab(e) {
    this.setData({ activeTab: e.currentTarget.dataset.key });
    this.load();
  },

  onAction(e) {
    const id = e.currentTarget.dataset.id;
    const act = e.currentTarget.dataset.act;
    const order = this.data.orders.filter(function (o) { return o.id === id; })[0];
    if (!order) return;
    if (act === 'cancel') this.confirmAndRun(order, '取消订单', '确定要取消这笔订单吗？', 'cancelOrder', '订单已取消');
    else if (act === 'pay') this.payOrder(order);
    else if (act === 'remind') wx.showToast({ title: '已提醒商家尽快发货', icon: 'none' });
    else if (act === 'contact') {
      // 客服电话来自后台「站点设置」common_shop_tel
      wx.makePhoneCall({ phoneNumber: this.data.shopTel || order.contactPhone || '13800001234', fail: function () {} });
    } else if (act === 'finish') {
      this.confirmAndRun(order, '确认服务完成', '服务人员已完成上门，是否确认？', 'finishOrder', '');
    } else if (act === 'receive') {
      this.confirmAndRun(order, '确认收货', '是否确认已收到商品？', 'receiveOrder', '');
    } else if (act === 'comment') this.commentOrder(order);
    else if (act === 'refund') {
      // 售后时限来自后台「站点设置」common_aftersale_time，前端透出提示
      const daysNote = this.data.aftersaleDays ? '（售后申请时限：支付后 ' + this.data.aftersaleDays + ' 天内）' : '';
      this.confirmAndRun(order, '申请售后', '提交后客服将在 1 个工作日内与您联系。' + daysNote, 'refundOrder', '退款申请已提交');
    }
    else if (act === 'again') this.reorder(order);
    else if (act === 'staffLoc') this.openStaffLocation(order);
  },

  /** 客户侧查看服务人员位置：wx.openLocation 打开腾讯地图视图 */
  openStaffLocation(order) {
    const lat = Number(order.staffLat);
    const lng = Number(order.staffLng);
    if (!lat || !lng) {
      wx.showToast({ title: '服务人员位置尚未上报', icon: 'none' });
      return;
    }
    wx.openLocation({
      latitude: lat,
      longitude: lng,
      name: '服务人员位置',
      address: order.address || '',
      scale: 14,
      fail: function () { wx.showToast({ title: '打开地图失败', icon: 'none' }); }
    });
  },

  /** 通用「二次确认 -> 调接口 -> 刷新」流程 */
  confirmAndRun(order, title, content, method, toastText) {
    wx.showModal({
      title: title,
      content: content,
      confirmColor: '#C2453D',
      success: (res) => {
        if (!res.confirm) return;
        store[method](order.id).then(() => {
          if (toastText) wx.showToast({ title: toastText, icon: 'none' });
          this.load();
        }).catch(api.toast);
      }
    });
  },

  /** 支付渠道来自后台「支付管理」：单渠道走确认弹窗，多渠道走选择面板，全停用则提示 */
  payOrder(order) {
    store.payments().then((res) => {
      const channels = res.payments || [];
      if (channels.length === 0) {
        wx.showToast({ title: '暂无启用的支付渠道，请在后台支付管理启用', icon: 'none' });
        return;
      }
      if (channels.length === 1) {
        wx.showModal({
          title: '确认支付',
          content: '支付渠道：' + channels[0].name + '，金额 ¥' + order.total,
          confirmText: '确认支付',
          confirmColor: '#C2453D',
          success: (res) => {
            if (!res.confirm) return;
            store.payOrder(order.id, channels[0].payment).then(() => {
              wx.showToast({ title: '支付成功', icon: 'success' });
              this.load();
            }).catch(api.toast);
          }
        });
      } else {
        wx.showActionSheet({
          itemList: channels.map(function (c) { return c.name; }),
          success: (res) => {
            const ch = channels[res.tapIndex];
            store.payOrder(order.id, ch.payment).then(() => {
              wx.showToast({ title: '已通过' + ch.name + '支付', icon: 'success' });
              this.load();
            }).catch(api.toast);
          }
        });
      }
    }).catch(api.toast);
  },

  commentOrder(order) {
    wx.showModal({
      title: '写下评价',
      content: '感谢您的评价，您的建议是我们改进的动力。',
      editable: true,
      confirmText: '提交',
      confirmColor: '#C2453D',
      success: (res) => {
        if (!res.confirm) return;
        const content = (res.content || '').trim();
        if (!content) {
          wx.showToast({ title: '评价内容不能为空', icon: 'none' });
          return;
        }
        store.commentOrder(order.id, content).then(() => {
          wx.showToast({ title: '感谢评价', icon: 'success' });
          this.load();
        }).catch(api.toast);
      }
    });
  },

  reorder(order) {
    store.reorder(order.id).then(() => {
      wx.showToast({ title: '已加入购物车', icon: 'success' });
      setTimeout(function () {
        wx.switchTab({ url: '/pages/cart/cart' });
      }, 400);
    }).catch(api.toast);
  },

  goShopping() {
    wx.switchTab({ url: '/pages/index/index' });
  }
});