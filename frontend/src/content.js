const p = __POLICY__
const free = p.free_from_inr.toLocaleString(p.locale)
export const prompts = [
  ['truck', 'How much is shipping?'],
  ['box', 'Where is my order?'],
  ['returns', 'What is your return policy?']
]
export const topics = [
  ['Delivery', 'We ship within ' + p.country + ' only. Standard shipping costs ₹' + p.standard_fee_inr +
    ' and is free on orders of ₹' + free + ' or more. Allow ' + p.delivery_business_days.join('–') +
    ' business days after dispatch.', 'truck'],
  ['Returns', 'You can return unused bags within ' + p.unused_return_days +
    ' days of delivery. Refunds take ' + p.refund_business_days.join('–') + ' business days after approval.', 'returns'],
  ['Payment', 'We accept ' + p.payments.join(' and ') + ' in ' + p.currency +
    '. Cash on delivery is unavailable. Never share payment details in chat.', 'card'],
  ['Contact', p.support_days + ', ' + p.support_hours + '. Our example address is ' + p.email +
    '. This fictional inbox is unmonitored.', 'mail']
]
export const faqs = [
  ['How do I track a parcel?', 'Look for the courier tracking link in your dispatch email. CloudAssist can explain the process but cannot look up individual orders.'],
  ['When does free shipping apply?', 'Standard delivery within ' + p.country + ' is free from ₹' + free + ', including orders of exactly ₹' + free + '.'],
  ['Can I return a bag I’ve used?', 'Only unused bags are eligible for return within ' + p.unused_return_days + ' days of delivery. CloudAssist cannot approve exceptions.'],
  ['What happens to my chat?', 'The conversation stays in this tab until you clear it or reload the page. Questions go to the assistant for a reply. No transcript is saved. Please leave out personal and order details.']
]
